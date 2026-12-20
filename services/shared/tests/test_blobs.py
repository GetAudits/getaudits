"""Blob stores for attachments and evidence (005 T9; moved to the shared package in 006 T1, A11).

`S3BlobStore` is checked against a fake client that records calls: nothing here reaches AWS.
"""

import pytest
from getaudits_shared.blobs import (
    HEAD_BYTES,
    MAX_SIZE,
    LocalBlobStore,
    S3BlobStore,
    allowed,
    sniff,
)

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 28
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 16
HEIC = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 20
PDF = b"%PDF-1.7\n" + b"\x00" * 23


@pytest.mark.parametrize(
    ("head", "content_type"),
    [
        (JPEG, "image/jpeg"),
        (PNG, "image/png"),
        (WEBP, "image/webp"),
        (HEIC, "image/heic"),
        (b"\x00\x00\x00\x18ftypmif1" + b"\x00" * 20, "image/heic"),
        (PDF, "application/pdf"),
        (b"MZ\x90\x00" + b"\x00" * 28, None),
        (b"", None),
    ],
)
def test_sniff_reads_magic_bytes(head, content_type):
    assert sniff(head) == content_type


def test_allowed_types_per_kind():
    assert allowed("photo", "image/jpeg")
    assert allowed("photo", "image/heic")
    assert not allowed("photo", "application/pdf")
    assert allowed("file", "application/pdf")
    assert not allowed("file", "image/png")
    assert not allowed("file", "text/html")


class FakeS3:
    def __init__(self, objects=None):
        self.calls = []
        self.objects = objects or {}

    def generate_presigned_post(self, **kw):
        self.calls.append(("post", kw))
        return {"url": "https://bucket.example/", "fields": {"key": kw["Key"]}}

    def get_object(self, **kw):
        self.calls.append(("get", kw))
        if kw["Key"] not in self.objects:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")

        class Body:
            def __init__(self, data):
                self.data = data

            def read(self):
                return self.data

        data = self.objects[kw["Key"]]
        return {"Body": Body(data[:32] if "Range" in kw else data)}

    def put_object(self, **kw):
        self.calls.append(("put", kw))
        self.objects[kw["Key"]] = kw["Body"]

    def delete_object(self, **kw):
        self.calls.append(("delete", kw))

    def put_object_tagging(self, **kw):
        self.calls.append(("tag", kw))

    def generate_presigned_url(self, method, Params, ExpiresIn):  # noqa: N803 (boto3 names)
        self.calls.append(("url", {"method": method, "Params": Params, "ExpiresIn": ExpiresIn}))
        return "https://bucket.example/signed"


def test_s3_upload_form_pins_type_size_and_expiry():
    s3 = FakeS3()
    store = S3BlobStore("audits-bucket", client=s3)
    form = store.upload_form("t/a/x", "image/png", MAX_SIZE)
    assert form["url"] == "https://bucket.example/"
    [(name, kw)] = s3.calls
    assert name == "post"
    assert kw["Bucket"] == "audits-bucket"
    assert kw["Key"] == "t/a/x"
    assert kw["Fields"] == {"Content-Type": "image/png"}
    assert {"Content-Type": "image/png"} in kw["Conditions"]
    assert ["content-length-range", 1, MAX_SIZE] in kw["Conditions"]
    assert kw["ExpiresIn"] == 600


def test_s3_head_reads_only_the_first_bytes_and_none_when_missing():
    s3 = FakeS3({"t/a/x": PNG + b"rest"})
    store = S3BlobStore("b", client=s3)
    assert store.head("t/a/x") == PNG[:32]
    assert s3.calls[0][1]["Range"] == "bytes=0-31"
    assert store.head("t/a/missing") is None


def test_s3_link_delete_and_removed_tag():
    s3 = FakeS3()
    store = S3BlobStore("b", client=s3)
    assert store.link("t/a/x", "photo 1.png", "image/png") == "https://bucket.example/signed"
    url = s3.calls[-1][1]
    assert url["method"] == "get_object"
    assert url["ExpiresIn"] == 300
    assert url["Params"]["ResponseContentType"] == "image/png"
    assert 'filename="photo 1.png"' in url["Params"]["ResponseContentDisposition"]
    store.delete("t/a/x")
    store.mark_removed("t/a/x")
    assert s3.calls[-2] == ("delete", {"Bucket": "b", "Key": "t/a/x"})
    tag = s3.calls[-1][1]
    assert tag["Tagging"] == {"TagSet": [{"Key": "state", "Value": "removed"}]}


def test_local_store_signs_uploads_and_links(tmp_path):
    store = LocalBlobStore(tmp_path, b"secret", prefix="/api/audits")
    form = store.upload_form("t/a/x", "image/png", MAX_SIZE, now=1000)
    assert form["url"] == "/api/audits/local-files/upload"
    fields = form["fields"]
    assert store.check_upload(fields, now=1000) == ("t/a/x", "image/png", MAX_SIZE)
    with pytest.raises(ValueError):
        store.check_upload(fields | {"key": "t/a/y"}, now=1000)
    with pytest.raises(ValueError):
        store.check_upload(fields, now=1000 + 601)
    store.write("t/a/x", PNG + b"more")
    assert store.head("t/a/x") == PNG[:32]
    link = store.link("t/a/x", "a.png", "image/png", now=1000)
    assert link.startswith("/api/audits/local-files/t/a/x?")
    assert store.check_link("t/a/x", link.split("?", 1)[1], now=1000)
    assert not store.check_link("t/a/y", link.split("?", 1)[1], now=1000)
    assert not store.check_link("t/a/x", link.split("?", 1)[1], now=1000 + 301)
    store.delete("t/a/x")
    assert store.head("t/a/x") is None


def test_local_store_refuses_keys_outside_its_folder(tmp_path):
    store = LocalBlobStore(tmp_path, b"secret", prefix="/api/audits")
    for key in ("../x", "/etc/passwd", "a/../../b", "a\\b"):
        with pytest.raises(ValueError):
            store.write(key, b"x")


def test_local_store_needs_the_owning_service_prefix(tmp_path):
    """006 T1: audits and actions both use the store, so the route prefix is always named."""
    with pytest.raises(TypeError):
        LocalBlobStore(tmp_path, b"secret")  # type: ignore[call-arg]
    store = LocalBlobStore(tmp_path, b"secret", prefix="/api/actions")
    assert store.link("t/a/x", "x.pdf", "application/pdf").startswith("/api/actions/local-files/")


def test_s3_put_and_get_whole_files():
    """006 T20: a service writes its own files (report PDFs) and reads them back (logos)."""
    s3 = FakeS3()
    store = S3BlobStore("b", client=s3)
    store.put("t/a/v1", b"%PDF-1.4 body", "application/pdf")
    name, kw = s3.calls[-1]
    assert name == "put"
    assert (kw["Bucket"], kw["Key"], kw["ContentType"]) == ("b", "t/a/v1", "application/pdf")
    assert store.get("t/a/v1") == b"%PDF-1.4 body"
    assert store.get("t/a/missing") is None


def test_local_store_put_and_get(tmp_path):
    store = LocalBlobStore(tmp_path, b"secret", prefix="/api/reports")
    store.put("t/a/v1", b"%PDF-1.4", "application/pdf")
    assert store.get("t/a/v1") == b"%PDF-1.4"
    assert store.get("t/a/v2") is None


# 008 T3: request files are checked by their first bytes against the type they claim.
def test_request_files_match_their_claimed_type() -> None:
    from getaudits_shared.blobs import CSV, DOC, DOCX, XLS, XLSX, allowed, matches

    zip_head = b"PK\x03\x04" + b"\x14\x00" * 13
    ole_head = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 24
    assert matches(DOCX, zip_head) and matches(XLSX, zip_head)
    assert matches(DOC, ole_head) and matches(XLS, ole_head)
    assert not matches(DOCX, ole_head) and not matches(DOC, zip_head)
    assert matches(CSV, b"name,score\nKitchen,90\n")
    cut = ("a" * (HEAD_BYTES - 4) + "Café,1\n").encode()[:HEAD_BYTES]
    assert matches(CSV, cut)  # a character cut at the end of a full sample
    assert not matches(CSV, b"name\x00score")
    assert not matches(CSV, b"\xff\xfe\xfd not text")
    assert matches("application/pdf", b"%PDF-1.7\n")
    assert not matches("application/pdf", zip_head)
    assert allowed("request", DOCX) and allowed("request", CSV)
    assert not allowed("request", "image/webp") and not allowed("request", "application/zip")


def test_a_short_csv_with_a_broken_last_character_is_refused() -> None:
    """CodeAnt on #375: the cut character allowance applies only to a full sample."""
    from getaudits_shared.blobs import CSV, matches

    assert not matches(CSV, b"a,b\xc3")
    assert matches(CSV, b"a" * (HEAD_BYTES - 1) + b"\xc3")
