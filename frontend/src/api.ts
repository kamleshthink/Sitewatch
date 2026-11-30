import type {
  ChangeResult,
  Finding,
  Photo,
  Priority,
  Project,
  Stage,
  Zone,
} from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = await response.json();
      message = typeof body.detail === "string" ? body.detail : message;
    } catch {
      // Use the status message when the server does not return JSON.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  projects: () => request<Project[]>("/api/projects"),
  createProject: (name: string, location: string) =>
    request<Project>("/api/projects", json({ name, location })),
  zones: (projectId: number) => request<Zone[]>(`/api/projects/${projectId}/zones`),
  createZone: (projectId: number, name: string) =>
    request<Zone>(`/api/projects/${projectId}/zones`, json({ name })),
  priorities: (projectId: number) =>
    request<Priority[]>(`/api/projects/${projectId}/priorities`),
  photos: (zoneId: number) => request<Photo[]>(`/api/zones/${zoneId}/photos`),
  upload: (zoneId: number, file: File) => {
    const body = new FormData();
    body.append("image", file);
    return request<Photo>(`/api/zones/${zoneId}/photos`, { method: "POST", body });
  },
  analyze: (photoId: number) =>
    request<{ photo_id: number; analysis_status: string }>(
      `/api/photos/${photoId}/analyze`,
      { method: "POST" },
    ),
  reviewFinding: (findingId: number, status: "confirmed" | "rejected") =>
    request<Finding>(`/api/findings/${findingId}`, jsonPatch({ status })),
  addFinding: (photoId: number, type: string, evidence: string) =>
    request<Finding>(`/api/photos/${photoId}/findings`, json({ type, evidence })),
  confirmStage: (photoId: number, stage: Stage) =>
    request<Photo>(`/api/photos/${photoId}`, jsonPatch({ stage_confirmed: stage })),
  compare: (beforeId: number, afterId: number) =>
    request<ChangeResult>(
      "/api/changes",
      json({ before_photo_id: beforeId, after_photo_id: afterId }),
    ),
  report: (projectId: number, zoneId: number) =>
    request<{
      project: Project;
      zone: Zone;
      photos: { photo: Photo; confirmed: Finding[]; unverified: Finding[] }[];
      disclaimer: string;
    }>(`/api/projects/${projectId}/zones/${zoneId}/report`),
};

function jsonPatch(body: unknown): RequestInit {
  return {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}
