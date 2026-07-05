import type { BaseRecord, DataProvider } from "@refinedev/core";
import { apiFetch } from "./api-client";

/**
 * Resource name -> Console API path. Every list endpoint here returns a
 * plain JSON array (no pagination/total from the API), so getList just
 * reports total = data.length — the console's own scale (single
 * household space per session) never needs real pagination.
 */
const RESOURCE_PATHS: Record<string, string> = {
  space: "/space",
  members: "/members",
  episodes: "/episodes",
  "fkb-entries": "/fkb/entries",
  "fkb-translations": "/fkb/translations",
  consensus: "/consensus",
  summaries: "/summaries",
  shares: "/shares",
  audit: "/audit",
};

function resourcePath(resource: string): string {
  const path = RESOURCE_PATHS[resource];
  if (!path) {
    throw new Error(`unknown resource: ${resource}`);
  }
  return path;
}

export const dataProvider: DataProvider = {
  getApiUrl: () => "",

  getList: async <TData extends BaseRecord = BaseRecord>({
    resource,
    filters,
  }: Parameters<NonNullable<DataProvider["getList"]>>[0]) => {
    const params = new URLSearchParams();
    for (const filter of filters ?? []) {
      if ("field" in filter && filter.value !== undefined) {
        params.set(filter.field, String(filter.value));
      }
    }
    const query = params.toString();
    const path = resourcePath(resource) + (query ? `?${query}` : "");
    const data = await apiFetch<TData[]>(path);
    return { data, total: data.length };
  },

  getOne: async <TData extends BaseRecord = BaseRecord>({
    resource,
    id,
  }: Parameters<NonNullable<DataProvider["getOne"]>>[0]) => {
    // None of these resources expose a single-item GET yet; the console
    // only ever needs the list view plus create/update/custom actions.
    const list = await apiFetch<TData[]>(resourcePath(resource));
    const data = list.find((row) => row.id === id);
    if (!data) {
      throw new Error(`${resource} ${id} not found`);
    }
    return { data };
  },

  getMany: async <TData extends BaseRecord = BaseRecord>({
    resource,
    ids,
  }: Parameters<NonNullable<DataProvider["getMany"]>>[0]) => {
    const list = await apiFetch<TData[]>(resourcePath(resource));
    return { data: list.filter((row) => ids.includes(row.id as string | number)) };
  },

  create: async <TData extends BaseRecord = BaseRecord>({
    resource,
    variables,
  }: Parameters<NonNullable<DataProvider["create"]>>[0]) => {
    const data = await apiFetch<TData>(resourcePath(resource), {
      method: "POST",
      body: JSON.stringify(variables),
    });
    return { data };
  },

  update: async <TData extends BaseRecord = BaseRecord>({
    resource,
    id,
    variables,
  }: Parameters<NonNullable<DataProvider["update"]>>[0]) => {
    const data = await apiFetch<TData>(`${resourcePath(resource)}/${id}`, {
      method: "PATCH",
      body: JSON.stringify(variables),
    });
    return { data };
  },

  deleteOne: async () => {
    throw new Error("no resource in this console supports delete (§7.3: append-only domain)");
  },

  custom: async <TData extends BaseRecord = BaseRecord>({
    url,
    method,
    payload,
  }: Parameters<NonNullable<DataProvider["custom"]>>[0]) => {
    const data = await apiFetch<TData>(url, {
      method: (method ?? "GET").toUpperCase(),
      body: payload !== undefined ? JSON.stringify(payload) : undefined,
    });
    return { data };
  },
};
