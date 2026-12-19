import type { ActionsClient, FormsClient, PlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  allActivityApiActionsAssigneeRulesActivityGet,
  allActivityApiActionsConfigurationsActivityGet,
  archiveConfigurationApiActionsConfigurationsConfigurationIdArchivePost,
  archiveRuleApiActionsAssigneeRulesRuleIdArchivePost,
  configurationActivityApiActionsConfigurationsConfigurationIdActivityGet,
  createConfigurationApiActionsConfigurationsPost,
  createRuleApiActionsAssigneeRulesPost,
  getConfigurationApiActionsConfigurationsConfigurationIdGet,
  listConfigurationsApiActionsConfigurationsGet,
  listRulesApiActionsAssigneeRulesGet,
  makeDefaultApiActionsAssigneeRulesRuleIdMakeDefaultPost,
  makeDefaultApiActionsConfigurationsConfigurationIdMakeDefaultPost,
  restoreConfigurationApiActionsConfigurationsConfigurationIdRestorePost,
  restoreRuleApiActionsAssigneeRulesRuleIdRestorePost,
  ruleActivityApiActionsAssigneeRulesRuleIdActivityGet,
  updateConfigurationApiActionsConfigurationsConfigurationIdPut,
  updateRuleApiActionsAssigneeRulesRuleIdPut,
} from "../api/generated/actions/sdk.gen";
import type {
  ConfigurationChange,
  ConfigurationIn,
  ConfigurationOut,
  PageActivityOut,
  PageConfigurationOut,
  PageRuleOut,
  RuleIn,
  RuleOut,
} from "../api/generated/actions/types.gen";
import { publishedApiFormsPublishedGet } from "../api/generated/forms/sdk.gen";
import { actionSettingPicksApiPlatformActionSettingPicksGet, lookupsApiPlatformLookupsGet } from "../api/generated/platform/sdk.gen";

export type Named = { id: string; name: string };
export type PickedLocation = Named & { code: string; companyName: string };
export type PickedPerson = Named & { email: string | null };
export type PickedField = Named & { fieldType: string };

/** Everything the settings screens pick from (006 T15). */
export type SettingPicks = {
  locations: PickedLocation[];
  people: PickedPerson[];
  fields: PickedField[];
  departments: Named[];
  /** Null when the caller may not read checklists; checklist choices are then shown by id only. */
  checklists: Named[] | null;
};

const PAGE = 100;
const MAX_PAGES = 20;

async function allChecklists(forms: FormsClient, signal: AbortSignal): Promise<Named[] | null> {
  const out: Named[] = [];
  try {
    for (let page = 1; page <= MAX_PAGES; page += 1) {
      const res = await unwrap(publishedApiFormsPublishedGet({ client: forms, signal, query: { page, size: PAGE } }));
      out.push(...res.items.map((c) => ({ id: c.checklistId, name: c.name })));
      if (out.length >= res.total || res.items.length < PAGE) break;
    }
    return out;
  } catch (err) {
    if (isAbort(err)) throw err;
    if (problemOf(err).status === 403) return null;
    throw err;
  }
}

export async function loadSettingPicks(
  clients: { platform: PlatformClient; forms: FormsClient },
  signal: AbortSignal,
): Promise<SettingPicks> {
  const [picks, lookups, checklists] = await Promise.all([
    unwrap(actionSettingPicksApiPlatformActionSettingPicksGet({ client: clients.platform, signal })),
    unwrap(lookupsApiPlatformLookupsGet({ client: clients.platform, signal, query: { kinds: "departments" } })),
    allChecklists(clients.forms, signal),
  ]);
  return {
    locations: picks.locations.map((l) => ({ id: l.id, name: l.name, code: l.code ?? "", companyName: l.companyName })),
    people: picks.users.map((p) => ({ id: p.id, name: p.name, email: p.email ?? null })),
    fields: picks.fields.map((f) => ({ id: f.id, name: f.displayName || f.fieldName, fieldType: f.fieldType })),
    departments: (lookups.departments ?? []).map((d) => ({ id: d.id, name: d.name })),
    checklists,
  };
}

export type ListQuery = { status: "active" | "archived"; search: string; page: number; size: number };

export function listConfigurations(client: ActionsClient, q: ListQuery, signal: AbortSignal): Promise<PageConfigurationOut> {
  return unwrap(
    listConfigurationsApiActionsConfigurationsGet({ client, signal, query: { status: q.status, search: q.search, page: q.page, size: q.size } }),
  );
}

export function getConfiguration(client: ActionsClient, id: string, signal?: AbortSignal): Promise<ConfigurationOut> {
  return unwrap(getConfigurationApiActionsConfigurationsConfigurationIdGet({ client, signal, path: { configuration_id: id } }));
}

export function createConfiguration(client: ActionsClient, body: ConfigurationIn): Promise<ConfigurationOut> {
  return unwrap(createConfigurationApiActionsConfigurationsPost({ client, body }));
}

export function updateConfiguration(client: ActionsClient, id: string, body: ConfigurationChange): Promise<ConfigurationOut> {
  return unwrap(updateConfigurationApiActionsConfigurationsConfigurationIdPut({ client, path: { configuration_id: id }, body }));
}

export function configurationMoves(client: ActionsClient, id: string) {
  const path = { configuration_id: id };
  return {
    archive: () => unwrap(archiveConfigurationApiActionsConfigurationsConfigurationIdArchivePost({ client, path })),
    restore: () => unwrap(restoreConfigurationApiActionsConfigurationsConfigurationIdRestorePost({ client, path })),
    makeDefault: () => unwrap(makeDefaultApiActionsConfigurationsConfigurationIdMakeDefaultPost({ client, path })),
  };
}

export function configurationLog(client: ActionsClient, id?: string) {
  return (page: number, size: number, signal: AbortSignal): Promise<PageActivityOut> =>
    unwrap(
      id
        ? configurationActivityApiActionsConfigurationsConfigurationIdActivityGet({ client, signal, path: { configuration_id: id }, query: { page, size } })
        : allActivityApiActionsConfigurationsActivityGet({ client, signal, query: { page, size } }),
    );
}

export type RuleQuery = ListQuery & { ruleType: RuleIn["ruleType"] | "all" };

export function listRules(client: ActionsClient, q: RuleQuery, signal: AbortSignal): Promise<PageRuleOut> {
  return unwrap(
    listRulesApiActionsAssigneeRulesGet({
      client,
      signal,
      query: { status: q.status, ruleType: q.ruleType === "all" ? undefined : q.ruleType, search: q.search, page: q.page, size: q.size },
    }),
  );
}

/** Every active rule, for the All assignees tab; at most 2000 are read. */
export async function allActiveRules(client: ActionsClient, signal: AbortSignal): Promise<RuleOut[]> {
  const out: RuleOut[] = [];
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const res = await listRules(client, { status: "active", ruleType: "all", search: "", page, size: PAGE }, signal);
    out.push(...res.items);
    if (out.length >= res.total || res.items.length < PAGE) break;
  }
  return out;
}

export function saveRule(client: ActionsClient, body: RuleIn, id?: string): Promise<RuleOut> {
  return unwrap(
    id
      ? updateRuleApiActionsAssigneeRulesRuleIdPut({ client, path: { rule_id: id }, body })
      : createRuleApiActionsAssigneeRulesPost({ client, body }),
  );
}

export function ruleMoves(client: ActionsClient, id: string) {
  const path = { rule_id: id };
  return {
    archive: () => unwrap(archiveRuleApiActionsAssigneeRulesRuleIdArchivePost({ client, path })),
    restore: () => unwrap(restoreRuleApiActionsAssigneeRulesRuleIdRestorePost({ client, path })),
    makeDefault: () => unwrap(makeDefaultApiActionsAssigneeRulesRuleIdMakeDefaultPost({ client, path })),
  };
}

export function ruleLog(client: ActionsClient, id?: string) {
  return (page: number, size: number, signal: AbortSignal): Promise<PageActivityOut> =>
    unwrap(
      id
        ? ruleActivityApiActionsAssigneeRulesRuleIdActivityGet({ client, signal, path: { rule_id: id }, query: { page, size } })
        : allActivityApiActionsAssigneeRulesActivityGet({ client, signal, query: { page, size } }),
    );
}
