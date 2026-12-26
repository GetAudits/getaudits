import { Button, ErrorPanel, PageHeader, Spinner, Status } from "@getaudits/ui-kit";
import { Fragment, useEffect, useMemo, useState, type ReactNode } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import {
  downloadReference,
  getReference,
  type Operation,
  type Reference,
  type SchemaNode,
} from "./apiKeysApi";
import "./reference.css";

const METHODS = ["get", "post", "put", "patch", "delete"] as const;
const refName = (ref: string) => ref.slice(ref.lastIndexOf("/") + 1);

/** Text with `code` spans, as the reference writes it. */
function Text({ value }: { value: string }) {
  return (
    <>
      {value.split(/(`[^`]+`)/).map((part, i) =>
        part.startsWith("`") && part.endsWith("`") ? <code key={i}>{part.slice(1, -1)}</code> : part,
      )}
    </>
  );
}

function Paragraphs({ value }: { value?: string }) {
  if (!value) return null;
  return (
    <>
      {value.split(/\n\n+/).map((para, i) => (
        <p key={i}>
          <Text value={para} />
        </p>
      ))}
    </>
  );
}

/** A schema as a short type, for example "list of PublicLocation" or "string or null". */
export function typeOf(node: SchemaNode | undefined): string {
  if (!node) return "any";
  if (node.$ref) return refName(node.$ref);
  if (node.anyOf) return node.anyOf.map(typeOf).join(" or ");
  if (node.enum) return `one of ${node.enum.map((v) => JSON.stringify(v)).join(", ")}`;
  const types = Array.isArray(node.type) ? node.type : node.type ? [node.type] : [];
  return (
    types
      .map((t) => (t === "array" ? `list of ${typeOf(node.items)}` : node.format && t === "string" ? node.format : t))
      .join(" or ") || "any"
  );
}

type Row = { name: string; field: SchemaNode; required: boolean };

/** A body's fields, with the members of a nested object as `parent.member` rows. */
function rowsOf(body: SchemaNode, prefix = ""): Row[] {
  const required = new Set(body.required ?? []);
  return Object.entries(body.properties ?? {}).flatMap(([name, field]) => {
    const row = { name: `${prefix}${name}`, field, required: required.has(name) };
    return field.properties ? [row, ...rowsOf(field, `${prefix}${name}.`)] : [row];
  });
}

function Fields({ schema, reference, caption }: { schema: SchemaNode; reference: Reference; caption: string }) {
  const body = schema.$ref ? reference.components.schemas[refName(schema.$ref)] : schema;
  if (!body?.properties) return <p>{typeOf(schema)}</p>;
  return (
    <div className="ga-data-table__scroll">
      <table className="ga-table">
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Field</th>
            <th scope="col">Type</th>
            <th scope="col">Required</th>
            <th scope="col">Notes</th>
          </tr>
        </thead>
        <tbody>
          {rowsOf(body).map(({ name, field, required }) => (
            <tr key={name}>
              <th scope="row">
                <code>{name}</code>
              </th>
              <td>{typeOf(field)}</td>
              <td>{required ? "Yes" : "No"}</td>
              <td>
                {field.description ?? ""}
                {field.maxLength ? ` At most ${field.maxLength} characters.` : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function OperationView({
  method,
  path,
  op,
  reference,
}: {
  method: string;
  path: string;
  op: Operation;
  reference: Reference;
}) {
  const body = op.requestBody?.content?.["application/json"]?.schema;
  const ok = Object.entries(op.responses).filter(([status]) => status.startsWith("2"));
  const errors = Object.keys(op.responses).filter((status) => !status.startsWith("2"));
  const name = `${method.toUpperCase()} ${path}`;
  return (
    <section aria-labelledby={op.operationId} className="ga-reference__operation">
      <h3 id={op.operationId}>
        <Status tone={method === "get" ? "run" : "ok"}>{method.toUpperCase()}</Status>{" "}
        <code>{path}</code>
      </h3>
      {op.summary ? <p>{op.summary}</p> : null}
      <Paragraphs value={op.description} />
      {op.parameters?.length ? (
        <div className="ga-data-table__scroll">
        <table className="ga-table">
          <caption>Parameters of {name}</caption>
          <thead>
            <tr>
              <th scope="col">Name</th>
              <th scope="col">In</th>
              <th scope="col">Type</th>
              <th scope="col">Required</th>
            </tr>
          </thead>
          <tbody>
            {op.parameters.map((p) => (
              <tr key={`${p.in}-${p.name}`}>
                <th scope="row">
                  <code>{p.name}</code>
                </th>
                <td>{p.in}</td>
                <td>{typeOf(p.schema)}</td>
                <td>{p.required ? "Yes" : "No"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      ) : null}
      {body ? (
        <Fields
          schema={body}
          reference={reference}
          caption={`Request body of ${name}${body.$ref ? ` (${refName(body.$ref)})` : ""}`}
        />
      ) : null}
      {ok.map(([status, response]) => (
        <p key={status}>
          Answers {status}
          {response.description && response.description !== "Successful Response" ? `: ${response.description}` : ""}.
        </p>
      ))}
      {errors.length ? <p>Errors: {errors.join(", ")}, in the error shape above.</p> : null}
    </section>
  );
}

/**
 * The public API reference in the product (feature 011 T12; FR-011-11), read from the same
 * OpenAPI document the API serves at /v1/openapi.json, with a download for developers.
 */
export function ApiReferencePage() {
  const client = usePlatformClient();
  const [reference, setReference] = useState<Reference | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    getReference(client, abort.signal)
      .then(setReference)
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setError(problemOf(err).message);
      });
    return () => abort.abort();
  }, [client, version]);

  const groups = useMemo(() => {
    const out = new Map<string, { method: string; path: string; op: Operation }[]>();
    for (const [path, operations] of Object.entries(reference?.paths ?? {})) {
      for (const method of METHODS) {
        const op = operations[method];
        if (!op) continue;
        const tag = op.tags?.[0] ?? "other";
        out.set(tag, [...(out.get(tag) ?? []), { method, path, op }]);
      }
    }
    return [...out.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [reference]);

  let content: ReactNode;
  if (error) {
    content = (
      <ErrorPanel title="Could not load the reference" message={error} onRetry={() => setVersion((v) => v + 1)} />
    );
  } else if (!reference) {
    content = <Spinner label="Loading the reference" />;
  } else {
    const errorSchema = reference.components.schemas.Error;
    content = (
      <div className="ga-reference">
        <nav aria-label="Reference sections" className="ga-reference__nav">
          <a href="#reference-start">Start here</a>
          {groups.map(([tag]) => (
            <a key={tag} href={`#tag-${tag.replace(/\W+/g, "-")}`}>
              {tag}
            </a>
          ))}
          <a href="#reference-errors">Errors</a>
        </nav>
        <div className="ga-reference__body">
        <h2 id="reference-start">Start here</h2>
        <p>
          Version {reference.info.version}. The API serves this document at <code>/v1/openapi.json</code>.
        </p>
        <Paragraphs value={reference.info.description} />
        <h2 id="reference-errors">Errors</h2>
        {errorSchema ? (
          <Fields schema={{ $ref: "#/components/schemas/Error" }} reference={reference} caption="Error" />
        ) : null}
        <ul>
          {Object.entries(reference.components.responses ?? {}).map(([name, response]) => (
            <li key={name}>
              {name.slice(1)}: {response.description}
            </li>
          ))}
        </ul>
        {groups.map(([tag, operations]) => (
          <Fragment key={tag}>
            <h2 id={`tag-${tag.replace(/\W+/g, "-")}`}>{tag}</h2>
            {operations.map(({ method, path, op }) => (
              <OperationView key={op.operationId} method={method} path={path} op={op} reference={reference} />
            ))}
          </Fragment>
        ))}
        </div>
      </div>
    );
  }

  return (
    <>
      <PageHeader
        title="API reference"
        description="What another system can read and write, and how."
        actions={
          <Button disabled={!reference} onClick={() => reference && downloadReference(reference)}>
            Download OpenAPI document
          </Button>
        }
      />
      {content}
    </>
  );
}
