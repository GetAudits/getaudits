import { unwrap } from "../api/errors";
import type { Client } from "../api/generated/client";
import {
  archiveCategoryApiPlatformTagCategoriesCategoryIdArchivePost,
  archiveTagApiPlatformTagsTagIdArchivePost,
  createCategoryApiPlatformTagCategoriesPost,
  createTagApiPlatformTagsPost,
  listCategoriesApiPlatformTagCategoriesGet,
  renameCategoryApiPlatformTagCategoriesCategoryIdPut,
  renameTagApiPlatformTagsTagIdPut,
  restoreCategoryApiPlatformTagCategoriesCategoryIdRestorePost,
  restoreTagApiPlatformTagsTagIdRestorePost,
  tagUsageApiPlatformTagsTagIdUsageGet,
} from "../api/generated/sdk.gen";
import type { CategoryOut, TagOut, TagUsage } from "../api/generated/types.gen";

export type { CategoryOut, TagOut, TagUsage };

export const listCategories = (client: Client, archived: boolean, signal?: AbortSignal) =>
  unwrap(listCategoriesApiPlatformTagCategoriesGet({ client, signal, query: { include_archived: archived } }));

export const createCategory = (client: Client, name: string) =>
  unwrap(createCategoryApiPlatformTagCategoriesPost({ client, body: { name } }));

export const renameCategory = (client: Client, id: string, name: string) =>
  unwrap(renameCategoryApiPlatformTagCategoriesCategoryIdPut({ client, path: { category_id: id }, body: { name } }));

export const setCategoryArchived = (client: Client, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveCategoryApiPlatformTagCategoriesCategoryIdArchivePost({ client, path: { category_id: id } })
      : restoreCategoryApiPlatformTagCategoriesCategoryIdRestorePost({ client, path: { category_id: id } }),
  );

export const createTag = (client: Client, categoryId: string, name: string) =>
  unwrap(createTagApiPlatformTagsPost({ client, body: { categoryId, name } }));

export const renameTag = (client: Client, id: string, name: string) =>
  unwrap(renameTagApiPlatformTagsTagIdPut({ client, path: { tag_id: id }, body: { name } }));

export const setTagArchived = (client: Client, id: string, archived: boolean) =>
  unwrap(
    archived
      ? archiveTagApiPlatformTagsTagIdArchivePost({ client, path: { tag_id: id } })
      : restoreTagApiPlatformTagsTagIdRestorePost({ client, path: { tag_id: id } }),
  );

export const tagUsage = (client: Client, id: string) =>
  unwrap(tagUsageApiPlatformTagsTagIdUsageGet({ client, path: { tag_id: id } }));
