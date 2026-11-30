import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type {
  ChangeResult,
  Finding,
  FindingType,
  Photo,
  Priority,
  Project,
  Stage,
  Zone,
} from "./types";

const stages: Stage[] = [
  "excavation", "foundation", "structural_frame", "masonry",
  "roofing", "finishing", "unclear",
];
const findingTypes: FindingType[] = [
  "no_helmet", "no_vest", "no_boots", "no_gloves", "no_goggle",
  "fall_edge", "excavation", "vehicle_proximity",
];

function titleCase(value: string) {
  return value.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function formatDate(value: string) {
  return new Date(value).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [zone, setZone] = useState<Zone | null>(null);
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [priorities, setPriorities] = useState<Priority[]>([]);
  const [selectedPhotoId, setSelectedPhotoId] = useState<number | null>(null);
  const [view, setView] = useState<"dashboard" | "zone" | "report">("dashboard");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [projectName, setProjectName] = useState("");
  const [projectLocation, setProjectLocation] = useState("");
  const [zoneName, setZoneName] = useState("");
  const [manualType, setManualType] = useState<FindingType>("fall_edge");
  const [manualEvidence, setManualEvidence] = useState("");
  const [beforeId, setBeforeId] = useState("");
  const [afterId, setAfterId] = useState("");
  const [changeResult, setChangeResult] = useState<ChangeResult | null>(null);
  const [report, setReport] = useState<Awaited<ReturnType<typeof api.report>> | null>(null);

  const selectedPhoto = useMemo(
    () => photos.find((photo) => photo.id === selectedPhotoId) ?? null,
    [photos, selectedPhotoId],
  );

  const refreshPhotos = useCallback(async (zoneId: number) => {
    const updated = await api.photos(zoneId);
    setPhotos(updated);
    setSelectedPhotoId((current) =>
      current && updated.some((photo) => photo.id === current)
        ? current
        : updated[0]?.id ?? null,
    );
    setBeforeId((current) => current || (updated.length > 1 ? String(updated[1].id) : ""));
    setAfterId((current) => current || (updated[0] ? String(updated[0].id) : ""));
    return updated;
  }, []);

  const refreshPriorities = useCallback(async (projectId: number) => {
    setPriorities(await api.priorities(projectId));
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await api.projects();
        if (!active) return;
        setProjects(data);
        if (data.length > 0) {
          setProject(data[0]);
          const [projectZones, projectPriorities] = await Promise.all([
            api.zones(data[0].id),
            api.priorities(data[0].id),
          ]);
          if (active) {
            setZones(projectZones);
            setPriorities(projectPriorities);
          }
        }
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Could not load projects");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!zone) {
      setPhotos([]);
      setSelectedPhotoId(null);
      return;
    }
    setError("");
    refreshPhotos(zone.id).catch((reason: unknown) =>
      setError(reason instanceof Error ? reason.message : "Could not load photos"),
    );
  }, [zone, refreshPhotos]);

  useEffect(() => {
    if (!zone || !photos.some((photo) => ["pending", "running"].includes(photo.analysis_status))) {
      return;
    }
    const timer = window.setInterval(() => {
      refreshPhotos(zone.id).catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Could not refresh photos"),
      );
      if (project) refreshPriorities(project.id).catch(() => undefined);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [zone, photos, project, refreshPhotos, refreshPriorities]);

  const perform = async (action: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The request could not be completed");
    } finally {
      setBusy(false);
    }
  };

  const chooseProject = (next: Project) => {
    setProject(next);
    setZone(null);
    setView("dashboard");
    setError("");
    Promise.all([api.zones(next.id), api.priorities(next.id)])
      .then(([nextZones, nextPriorities]) => {
        setZones(nextZones);
        setPriorities(nextPriorities);
      })
      .catch((reason: unknown) =>
        setError(reason instanceof Error ? reason.message : "Could not load project"),
      );
  };

  const createProject = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void perform(async () => {
      const created = await api.createProject(projectName.trim(), projectLocation.trim());
      const updatedProjects = await api.projects();
      setProjects(updatedProjects);
      setProject(created);
      setZones([]);
      setPriorities([]);
      setProjectName("");
      setProjectLocation("");
    });
  };

  const createZone = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!project) return;
    void perform(async () => {
      const created = await api.createZone(project.id, zoneName.trim());
      const updated = await api.zones(project.id);
      setZones(updated);
      setPriorities(await api.priorities(project.id));
      setZoneName("");
      setZone(created);
      setView("zone");
    });
  };

  const openZone = (next: Zone) => {
    setZone(next);
    setSelectedPhotoId(null);
    setBeforeId("");
    setAfterId("");
    setChangeResult(null);
    setView("zone");
  };

  const uploadPhoto = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file || !zone) return;
    void perform(async () => {
      if (!["image/jpeg", "image/png"].includes(file.type)) {
        throw new Error("Choose a JPEG or PNG photo.");
      }
      const photo = await api.upload(zone.id, file);
      await api.analyze(photo.id);
      await refreshPhotos(zone.id);
      if (project) await refreshPriorities(project.id);
    });
    event.target.value = "";
  };

  const analyzePhoto = (photoId: number) => {
    void perform(async () => {
      await api.analyze(photoId);
      if (zone) await refreshPhotos(zone.id);
    });
  };

  const reviewFinding = (findingId: number, status: "confirmed" | "rejected") => {
    void perform(async () => {
      await api.reviewFinding(findingId, status);
      if (zone) await refreshPhotos(zone.id);
      if (project) await refreshPriorities(project.id);
    });
  };

  const addManualFinding = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedPhoto) return;
    void perform(async () => {
      await api.addFinding(selectedPhoto.id, manualType, manualEvidence.trim());
      setManualEvidence("");
      if (zone) await refreshPhotos(zone.id);
      if (project) await refreshPriorities(project.id);
    });
  };

  const confirmStage = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedPhoto) return;
    const form = new FormData(event.currentTarget);
    const stage = String(form.get("stage")) as Stage;
    void perform(async () => {
      await api.confirmStage(selectedPhoto.id, stage);
      if (zone) await refreshPhotos(zone.id);
    });
  };

  const compare = () => {
    if (!beforeId || !afterId || beforeId === afterId) {
      setError("Choose two different photos from this zone.");
      return;
    }
    void perform(async () => {
      setChangeResult(await api.compare(Number(beforeId), Number(afterId)));
    });
  };

  const openReport = () => {
    if (!project || !zone) return;
    void perform(async () => {
      setReport(await api.report(project.id, zone.id));
      setView("report");
    });
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <button className="brand" onClick={() => { setView("dashboard"); setZone(null); }}>
          <span className="brand-mark">S</span>
          <span>sitewatch<small>FIELD INTELLIGENCE</small></span>
        </button>
        <div className="side-label">WORKSPACE</div>
        <button className={`side-link ${view === "dashboard" ? "active" : ""}`} onClick={() => { setView("dashboard"); setZone(null); }}>
          <span className="side-icon">▦</span> Project overview
        </button>
        <div className="side-label side-project-label">PROJECTS</div>
        <div className="project-switcher">
          {projects.map((item) => (
            <button key={item.id} className={`project-link ${project?.id === item.id ? "selected" : ""}`} onClick={() => chooseProject(item)}>
              <span className="project-dot" />{item.name}
            </button>
          ))}
          {projects.length === 0 && <p className="sidebar-empty">Projects you create appear here.</p>}
        </div>
        <div className="sidebar-note">
          <span className="note-dot" />
          <div><strong>Decision support</strong><p>AI flags what may need a closer look. An engineer makes the call.</p></div>
        </div>
        <div className="sidebar-foot">SITE SAFETY, WITH HUMAN OVERSIGHT</div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span><b>/</b>
            <strong>{view === "report" ? "Inspection report" : zone?.name ?? project?.name ?? "Projects"}</strong>
          </div>
          <div className="topbar-right">
            <span className="system-status"><i /> Local workspace</span>
            <span className="avatar">EN</span>
          </div>
        </header>

        <div className="page-wrap">
          {error && <div className="error-banner" role="alert"><span>{error}</span><button onClick={() => setError("")}>Dismiss</button></div>}
          {loading ? (
            <div className="page-loading"><span className="spinner" /> Loading workspace…</div>
          ) : view === "report" && report ? (
            <ReportView report={report} onBack={() => setView("zone")} />
          ) : view === "zone" && zone ? (
            <section>
              <div className="page-heading heading-row">
                <div><button className="back-link" onClick={() => { setView("dashboard"); setZone(null); }}>← Project overview</button>
                  <p className="eyebrow">{project?.name ?? "PROJECT"} / SITE ZONE</p>
                  <h1>{zone.name}</h1>
                  <p className="subheading">Photo review and field observations for this viewpoint.</p>
                </div>
                <label className={`button primary upload-button ${busy ? "disabled" : ""}`}>
                  <span>＋</span> Add site photo
                  <input type="file" accept="image/jpeg,image/png" capture="environment" onChange={uploadPhoto} disabled={busy} />
                </label>
              </div>
              <div className="zone-metrics">
                <Metric label="PHOTO LOG" value={String(photos.length).padStart(2, "0")} note="Images in this zone" />
                <Metric label="CURRENT PRIORITY" value={priorities.find((item) => item.zone_id === zone.id)?.priority ?? "NOT ASSESSED"} note="From latest analysed photo" />
                <Metric label="LATEST CAPTURE" value={photos[0] ? formatDate(photos[0].taken_at) : "—"} note={photos[0]?.analysis_status ?? "No photos yet"} />
              </div>
              {photos.length === 0 ? (
                <EmptyState title="No photos in this zone yet" text="Add a photo from this fixed viewpoint to start a visual record. JPEG and PNG up to 10 MB." />
              ) : (
                <div className="zone-layout">
                  <section className="panel timeline-panel">
                    <PanelHeading title="Photo timeline" detail={`${photos.length} capture${photos.length === 1 ? "" : "s"}`} />
                    <div className="timeline-list">
                      {photos.map((item) => (
                        <button key={item.id} className={`timeline-item ${selectedPhotoId === item.id ? "selected" : ""}`} onClick={() => { setSelectedPhotoId(item.id); setChangeResult(null); }}>
                          <img src={item.file_url} alt="" />
                          <span className="timeline-copy"><strong>{formatDate(item.taken_at)}</strong><small>{item.stage_confirmed ? titleCase(item.stage_confirmed) : item.stage_suggested ? `Suggested: ${titleCase(item.stage_suggested)}` : "Stage not assessed"}</small></span>
                          <span className={`status-pill status-${item.analysis_status}`}>{titleCase(item.analysis_status)}</span>
                        </button>
                      ))}
                    </div>
                    <div className="compare-box">
                      <PanelHeading title="Compare viewpoints" detail="Select two photos from this zone" />
                      <label className="field-label">BEFORE
                        <select value={beforeId} onChange={(event) => { setBeforeId(event.target.value); setChangeResult(null); }}>
                          <option value="">Select earlier photo</option>
                          {photos.map((item) => <option key={item.id} value={item.id}>{formatDate(item.taken_at)}</option>)}
                        </select>
                      </label>
                      <label className="field-label">AFTER
                        <select value={afterId} onChange={(event) => { setAfterId(event.target.value); setChangeResult(null); }}>
                          <option value="">Select later photo</option>
                          {photos.map((item) => <option key={item.id} value={item.id}>{formatDate(item.taken_at)}</option>)}
                        </select>
                      </label>
                      <button className="button secondary full-button" onClick={compare} disabled={busy || photos.length < 2}>Find visible changes</button>
                      {photos.length < 2 && <p className="hint">Add another photo from the same spot to compare changes.</p>}
                      {changeResult && <div className={`change-result ${changeResult.status === "ok" ? "" : "warning"}`}>
                        {changeResult.status === "ok" ? <><strong>Comparison complete</strong><span>{changeResult.regions.length} changed region(s) flagged · {Math.round((changeResult.changed_fraction ?? 0) * 100)}% of comparable area</span></> : <><strong>Viewpoint not matched</strong><span>{changeResult.message}</span></>}
                      </div>}
                    </div>
                  </section>
                  <section className="review-column">
                    {selectedPhoto ? (
                      <>
                        <div className="panel photo-panel">
                          <PanelHeading title="Field image" detail={formatDate(selectedPhoto.taken_at)} action={
                            <button className="text-button" onClick={() => analyzePhoto(selectedPhoto.id)} disabled={busy || ["pending", "running"].includes(selectedPhoto.analysis_status)}>↻ Run analysis</button>
                          } />
                          {selectedPhoto.analysis_status === "pending" || selectedPhoto.analysis_status === "running" ? (
                            <div className="analysis-banner"><span className="spinner" /> Analysis running — results will appear when ready.</div>
                          ) : null}
                          {selectedPhoto.analysis_status === "failed" && <div className="analysis-error">{selectedPhoto.analysis_error || "Analysis failed. Check model setup and retry."}</div>}
                          {selectedPhoto.analysis_error && selectedPhoto.analysis_status === "done" && <div className="analysis-error">{selectedPhoto.analysis_error}</div>}
                          <PhotoCanvas photo={selectedPhoto} changes={changeResult?.status === "ok" && Number(beforeId) === selectedPhoto.id ? changeResult.regions : []} />
                          <div className="image-caption"><span>PHOTO #{String(selectedPhoto.id).padStart(4, "0")}</span><span>Original metadata removed on upload</span></div>
                        </div>
                        <div className="panel review-panel">
                          <PanelHeading title="Review observations" detail={`${selectedPhoto.findings.length} item${selectedPhoto.findings.length === 1 ? "" : "s"}`} />
                          <StageReview photo={selectedPhoto} onSubmit={confirmStage} />
                          <div className="section-rule" />
                          {selectedPhoto.findings.length === 0 ? (
                            <EmptyState title="No issues detected by the system - manual check still required" text="Automated results can miss hazards. Review the full work area in person." compact />
                          ) : (
                            <div className="finding-list">
                              {selectedPhoto.findings.map((finding) => <FindingCard key={finding.id} finding={finding} onReview={reviewFinding} />)}
                            </div>
                          )}
                          <form className="manual-form" onSubmit={addManualFinding}>
                            <p className="eyebrow">ENGINEER OBSERVATION</p>
                            <div className="manual-row">
                              <select aria-label="Finding type" value={manualType} onChange={(event) => setManualType(event.target.value as FindingType)}>
                                {findingTypes.map((type) => <option key={type} value={type}>{titleCase(type)}</option>)}
                              </select>
                              <input aria-label="Evidence note" value={manualEvidence} onChange={(event) => setManualEvidence(event.target.value)} placeholder="What did you observe?" required maxLength={1000} />
                              <button className="button secondary" disabled={busy}>Add</button>
                            </div>
                            <small>Manual entries are recorded as confirmed by the engineer.</small>
                          </form>
                        </div>
                        <div className="report-action"><span>Need a printable inspection summary?</span><button className="text-button" onClick={openReport} disabled={busy}>Open zone report →</button></div>
                      </>
                    ) : <EmptyState title="Choose a photo" text="Select a capture from the timeline to review it." />}
                  </section>
                </div>
              )}
            </section>
          ) : (
            <Dashboard
              project={project}
              projects={projects}
              zones={zones}
              priorities={priorities}
              busy={busy}
              projectName={projectName}
              projectLocation={projectLocation}
              zoneName={zoneName}
              onProjectName={setProjectName}
              onProjectLocation={setProjectLocation}
              onZoneName={setZoneName}
              onCreateProject={createProject}
              onCreateZone={createZone}
              onChooseProject={chooseProject}
              onOpenZone={openZone}
            />
          )}
          <footer className="page-footer"><span>Sitewatch · Field decision support</span><span>AI suggestions are unverified until reviewed by a person.</span></footer>
        </div>
      </main>
    </div>
  );
}

function Dashboard(props: {
  project: Project | null;
  projects: Project[];
  zones: Zone[];
  priorities: Priority[];
  busy: boolean;
  projectName: string;
  projectLocation: string;
  zoneName: string;
  onProjectName: (value: string) => void;
  onProjectLocation: (value: string) => void;
  onZoneName: (value: string) => void;
  onCreateProject: (event: React.FormEvent<HTMLFormElement>) => void;
  onCreateZone: (event: React.FormEvent<HTMLFormElement>) => void;
  onChooseProject: (project: Project) => void;
  onOpenZone: (zone: Zone) => void;
}) {
  const assessedCount = props.priorities.filter((item) => item.priority !== "NOT ASSESSED").length;
  return (
    <section>
      <div className="page-heading">
        <p className="eyebrow">SITE OPERATIONS / OVERVIEW</p>
        <h1>{props.project ? `Good afternoon, Engineer` : "Your site workspace"}</h1>
        <p className="subheading">{props.project ? `${props.project.name}${props.project.location ? ` · ${props.project.location}` : ""} — a visual record of progress and field observations.` : "Create a project to begin tracking site photos, observations, and inspection priorities."}</p>
      </div>
      {props.projects.length > 1 && <div className="project-tabs">{props.projects.map((item) => <button key={item.id} className={props.project?.id === item.id ? "current" : ""} onClick={() => props.onChooseProject(item)}>{item.name}</button>)}</div>}
      {props.project && <div className="overview-metrics">
        <Metric label="SITE ZONES" value={String(props.zones.length).padStart(2, "0")} note="Tracked viewpoints" />
        <Metric label="ASSESSED ZONES" value={`${assessedCount} / ${props.zones.length}`} note="Latest photo analysed" />
        <Metric label="ATTENTION NEEDED" value={String(props.priorities.filter((item) => item.priority === "HIGH" || item.priority === "MEDIUM").length).padStart(2, "0")} note="Review with site team" />
      </div>}
      <div className="dashboard-grid">
        <section className="panel priority-panel">
          <PanelHeading title="Inspection priorities" detail="Rule-based · latest analysed photo per zone" />
          {!props.project ? (
            <EmptyState title="Start with a project" text="A project keeps site zones and their photo timelines together." compact />
          ) : props.priorities.length === 0 ? (
            <EmptyState title="No zones added" text="Add a zone below to create your first fixed viewpoint." compact />
          ) : (
            <div className="priority-list">
              {props.priorities.map((item) => (
                <button key={item.zone_id} className="priority-row" onClick={() => {
                  const target = props.zones.find((candidate) => candidate.id === item.zone_id);
                  if (target) props.onOpenZone(target);
                }}>
                  <span className={`priority-mark priority-${item.priority.toLowerCase().replace(" ", "-")}`} aria-hidden="true" />
                  <span className="priority-main"><strong>{item.zone_name}</strong><small>{item.priority === "NOT ASSESSED" ? "No analysed photo yet" : item.reasons.length ? item.reasons.map((finding) => titleCase(finding.type)).join(" · ") : "No model findings recorded"}</small></span>
                  {item.stale && <span className="stale-label">Older than 7 days</span>}
                  <span className={`priority-label label-${item.priority.toLowerCase().replace(" ", "-")}`}>{item.priority}</span>
                  {item.score !== null && <span className="priority-score">{item.score}</span>}
                  <span className="row-arrow">→</span>
                </button>
              ))}
            </div>
          )}
          <div className="priority-disclaimer">A low score is not a safety clearance. A photo cannot show what is outside its frame.</div>
        </section>
        <section className="panel zones-panel">
          <PanelHeading title="Site zones" detail="Use a consistent photo viewpoint" />
          {props.zones.length === 0 ? (
            <EmptyState title="No zones to show" text="Create a site zone such as “Block A · East side”." compact />
          ) : (
            <div className="zone-card-list">{props.zones.map((item) => {
              const status = props.priorities.find((priority) => priority.zone_id === item.id);
              return <button className="zone-card" key={item.id} onClick={() => props.onOpenZone(item)}>
                <span className="zone-icon">⌖</span>
                <span><strong>{item.name}</strong><small>{status?.priority ?? "NOT ASSESSED"} · open photo log</small></span>
                <span className="row-arrow">↗</span>
              </button>;
            })}</div>
          )}
          {props.project && <form className="inline-create" onSubmit={props.onCreateZone}>
            <input aria-label="New zone name" value={props.zoneName} onChange={(event) => props.onZoneName(event.target.value)} placeholder="Add a site zone…" required maxLength={120} />
            <button className="button secondary" disabled={props.busy}>Add zone</button>
          </form>}
        </section>
      </div>
      <section className="panel create-project-panel">
        <PanelHeading title={props.project ? "Add another project" : "Create a project"} detail={props.project ? "Keep another site in a separate workspace" : "Your field workspace starts here"} />
        <form className="project-form" onSubmit={props.onCreateProject}>
          <label className="field-label">PROJECT NAME<input value={props.projectName} onChange={(event) => props.onProjectName(event.target.value)} placeholder="e.g. North Tower" required maxLength={120} /></label>
          <label className="field-label">LOCATION<input value={props.projectLocation} onChange={(event) => props.onProjectLocation(event.target.value)} placeholder="Site or city (optional)" maxLength={200} /></label>
          <button className="button primary" disabled={props.busy}>Create project <span>→</span></button>
        </form>
      </section>
      <div className="safety-callout"><span className="callout-icon">i</span><p><strong>Built for a human in the loop.</strong> Every AI and detector observation is a suggestion, not a verdict. Always verify in person; this tool does not certify site safety.</p></div>
    </section>
  );
}

function Metric({ label, value, note }: { label: string; value: string; note: string }) {
  return <div className="metric"><span>{label}</span><strong>{value}</strong><small>{note}</small></div>;
}

function PanelHeading({ title, detail, action }: { title: string; detail?: string; action?: React.ReactNode }) {
  return <div className="panel-heading"><div><h2>{title}</h2>{detail && <p>{detail}</p>}</div>{action}</div>;
}

function EmptyState({ title, text, compact = false }: { title: string; text: string; compact?: boolean }) {
  return <div className={`empty-state ${compact ? "compact" : ""}`}><span className="empty-glyph">○</span><strong>{title}</strong><p>{text}</p></div>;
}

function StageReview({ photo, onSubmit }: { photo: Photo; onSubmit: (event: React.FormEvent<HTMLFormElement>) => void }) {
  return <form className="stage-review" onSubmit={onSubmit}>
    <div><span className="eyebrow">CONSTRUCTION STAGE</span><p>{photo.stage_suggested ? <>Suggested: <strong>{titleCase(photo.stage_suggested)}</strong></> : "No stage suggestion available"}</p>{photo.stage_confirmed && <small>Engineer confirmed: {titleCase(photo.stage_confirmed)}</small>}</div>
    <select name="stage" defaultValue={photo.stage_confirmed ?? photo.stage_suggested ?? "unclear"} aria-label="Confirm construction stage">{stages.map((stage) => <option key={stage} value={stage}>{titleCase(stage)}</option>)}</select>
    <button className="button small-button secondary">Confirm stage</button>
  </form>;
}

function PhotoCanvas({ photo, changes }: { photo: Photo; changes: number[][] }) {
  const [dimensions, setDimensions] = useState({ width: 0, height: 0 });
  return <div className="photo-canvas">
    <img src={photo.file_url} alt={`Construction site photo ${photo.id}`} onLoad={(event) => setDimensions({ width: event.currentTarget.naturalWidth, height: event.currentTarget.naturalHeight })} />
    {dimensions.width > 0 && <svg className="box-overlay" viewBox={`0 0 ${dimensions.width} ${dimensions.height}`} preserveAspectRatio="none" aria-label="Detected and changed regions">
      {photo.findings.filter((finding) => finding.box).map((finding) => {
        const box = finding.box!;
        return <g key={finding.id}><rect x={box[0]} y={box[1]} width={box[2] - box[0]} height={box[3] - box[1]} className={`finding-box ${finding.status}`} /><text x={box[0]} y={Math.max(14, box[1] - 4)} className="finding-box-label">{titleCase(finding.type)}</text></g>;
      })}
      {changes.map(([x, y, width, height], index) => <rect key={`change-${index}`} x={x} y={y} width={width} height={height} className="change-box" />)}
    </svg>}
  </div>;
}

function FindingCard({ finding, onReview }: { finding: Finding; onReview: (id: number, status: "confirmed" | "rejected") => void }) {
  return <article className={`finding-card ${finding.status === "rejected" ? "rejected" : ""}`}>
    <span className={`finding-symbol finding-${finding.status}`} aria-hidden="true">{finding.status === "confirmed" ? "✓" : finding.status === "rejected" ? "×" : "!"}</span>
    <div className="finding-copy"><strong>{titleCase(finding.type)}</strong><span>{finding.evidence || `${Math.round(finding.confidence * 100)}% detector confidence`}</span><div className="finding-meta"><span className={`source-tag source-${finding.source}`}>{titleCase(finding.source)}</span><span>{finding.status}</span>{finding.source !== "manual" && <span>{Math.round(finding.confidence * 100)}% confidence</span>}</div></div>
    {finding.status === "unverified" && <div className="finding-actions"><button title="Confirm after checking on site" onClick={() => onReview(finding.id, "confirmed")}>Confirm</button><button title="Reject after checking on site" onClick={() => onReview(finding.id, "rejected")}>Reject</button></div>}
  </article>;
}

function ReportView({ report, onBack }: { report: NonNullable<Awaited<ReturnType<typeof api.report>>>; onBack: () => void }) {
  return <section className="report-view">
    <div className="page-heading heading-row"><div><button className="back-link" onClick={onBack}>← Back to zone</button><p className="eyebrow">PRINTABLE FIELD SUMMARY</p><h1>{report.zone.name}</h1><p className="subheading">{report.project.name} · Generated {new Date().toLocaleDateString()}</p></div><button className="button secondary no-print" onClick={() => window.print()}>Print report</button></div>
    <div className="report-disclaimer">{report.disclaimer}</div>
    {report.photos.length === 0 ? <EmptyState title="No photo records" text="Add and analyse photos before creating a useful inspection summary." /> : report.photos.map((row) => <article className="report-photo panel" key={row.photo.id}>
      <div className="report-photo-header"><div><strong>{formatDate(row.photo.taken_at)}</strong><small>Stage: {row.photo.stage_confirmed ? titleCase(row.photo.stage_confirmed) : row.photo.stage_suggested ? `${titleCase(row.photo.stage_suggested)} (suggested)` : "Not assessed"}</small></div><span className={`status-pill status-${row.photo.analysis_status}`}>{titleCase(row.photo.analysis_status)}</span></div>
      <img src={row.photo.file_url} alt={`Site photo ${row.photo.id}`} />
      <div className="report-findings"><div><strong>Confirmed findings</strong>{row.confirmed.length ? row.confirmed.map((finding) => <p key={finding.id}>{titleCase(finding.type)} · {finding.source}{finding.evidence ? ` — ${finding.evidence}` : ""}</p>) : <p>None recorded.</p>}</div><div><strong>Unverified suggestions</strong>{row.unverified.length ? row.unverified.map((finding) => <p key={finding.id}>{titleCase(finding.type)} · {finding.source}{finding.evidence ? ` — ${finding.evidence}` : ""}</p>) : <p>None recorded.</p>}</div></div>
    </article>)}
    <p className="report-disclaimer bottom">{report.disclaimer} Review all relevant areas in person.</p>
  </section>;
}
