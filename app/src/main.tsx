import { useDeferredValue, useEffect, useState, useRef, useMemo } from "react";
import { createRoot } from "react-dom/client";
import PaperPane from "./PaperPane.tsx";
import {
  Compass,
  Library,
  Layers3,
  Settings2,
  Search,
  Bookmark,
  ChevronRight,
  ArrowUpRight,
  BookOpen,
  FlaskConical,
  CodeXml,
  ChartNoAxesColumn,
  Workflow,
  Sparkles,
  X,
  Check,
  Download,
  ThumbsUp,
  ThumbsDown,
  Copy,
  CircleHelp,
  Power,
  Boxes,
  RefreshCw,
  Globe,
  Laptop,
  ArrowRight,
  Plus,
  FolderOpen,
  Feather,
  Lightbulb,
  Palette,
  BriefcaseBusiness,
  CircleDollarSign,
  SlidersHorizontal,
  Menu,
} from "lucide-react";
import {
  prepareIndex,
  ranked,
  topics,
  related,
  notes,
  type Skill,
  type Profile,
} from "./search.ts";
import {
  agents,
  targets,
  desktop,
  api,
  data,
  indexed,
  sets,
  download,
  load,
  persist,
  safeLink,
  viewFiles,
  type Inventory,
} from "./core.ts";
const pages = ["Discover", "For you", "My library", "Collections", "Settings"];
const icons = [Compass, Sparkles, Library, Layers3, Settings2];
const topicIcons = [
  FlaskConical,
  ChartNoAxesColumn,
  Feather,
  CodeXml,
  BriefcaseBusiness,
  CircleDollarSign,
  Palette,
];

const art = [
  Workflow,
  BookOpen,
  CodeXml,
  Lightbulb,
  ChartNoAxesColumn,
  Feather,
  FlaskConical,
  Boxes,
];
const cats: Record<string, number> = {
  "Planning and workflow": 0,
  "Literature and citations": 1,
  "Code review": 2,
  "Research strategy": 3,
  "Statistics and study design": 4,
  "Writing and review": 5,
  "Biological interpretation": 6,
};
function Emblem({ s }: { s: Skill }) {
  const i = Object.hasOwn(cats, s.cat) ? cats[s.cat] : 7;
  const Icon = art[i];
  return (
    <span className={"emblem c" + i}>
      <Icon size={21} />
    </span>
  );
}
function Landscape() {
  return (
    <svg className="land" viewBox="0 0 480 186" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id="fog">
          <stop stopColor="#f3f2e8" />
          <stop offset=".6" stopColor="#f3f2e8" stopOpacity="0" />
        </linearGradient>
      </defs>
      <circle cx="345" cy="71" r="41" fill="#e89c66" />
      {[0, 1, 2].map((j) => (
        <g key={j}>
          {Array.from({ length: 24 }, (_, i) => {
            const y = 95 + j * 28 + i * 3.35;
            return (
              <path
                key={i}
                d={
                  "M0 " +
                  (y + 23) +
                  " C125 " +
                  (y - 61) +
                  " 177 " +
                  (y + 42 - j * 8) +
                  " 295 " +
                  (y - 6 + j * 2) +
                  " S400 " +
                  (y - 65 + j * 24 + i * 0.6) +
                  " 500 " +
                  (y - 44 - j * 6) +
                  (i === 0 ? " V250H0Z" : "")
                }
                stroke={["#adc0a4", "#739989", "#356960"][j]}
                fill={i === 0 ? "#f3f2e8" : "none"}
                strokeWidth="1.1"
              />
            );
          })}
        </g>
      ))}
      <path
        stroke="#345e51"
        strokeWidth="1.7"
        d="M239 35q6 -3 11 2q4 -7 11 -6m9 15q5 -4 10 1q3 -6 9 -6m-70 11q4 -2 8 2q4 -5 8 -5"
      />
      <path fill="url(#fog)" d="M0 0h480v186H0z" />
    </svg>
  );
}
function Modal({
  close,
  children,
}: {
  close: () => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="dialog-title"
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <button className="icon close" aria-label="Close" onClick={close}>
          <X />
        </button>
        {children}
      </div>
    </dialog>
  );
}
function Preview({ s }: { s: Skill }) {
  const files = useMemo(() => viewFiles(s.name), [s.name]);
  const [file, setFile] = useState("SKILL.md");
  return (
    <details>
      <summary>Inspect all {s.count} packaged files</summary>
      <select
        aria-label="File to inspect"
        value={file}
        onChange={(e) => setFile(e.target.value)}
      >
        {Object.keys(files).map((f) => (
          <option key={f}>{f}</option>
        ))}
      </select>
      <pre>{files[file]?.()?.slice(0, 120000)}</pre>
    </details>
  );
}
type Scan = Pick<Skill, "commands" | "allowed_tools" | "unscanned">;

function ScanDetails({ scan, warnings }: { scan: Scan; warnings: string[] }) {
  return (
    <>
      {!!scan.allowed_tools?.length && (
        <p>
          <b>Allowed tools</b> · {scan.allowed_tools.join(", ")}
        </p>
      )}
      {warnings.some((w) => w.includes("unrestricted Bash")) && (
        <p className="notice warn">
          <b>Unrestricted Bash is pre-approved.</b> This skill requests
          permission to run any shell command without asking again.
        </p>
      )}
      {!!scan.unscanned?.length && (
        <div className="notice warn">
          <b>Files not scanned</b>
          <ul>
            {scan.unscanned.map((f) => (
              <li key={f}>
                <code>{f}</code>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}

function CommandWarning({
  commands,
  accepted,
  onAccept,
}: {
  commands: Skill["commands"];
  accepted?: boolean;
  onAccept?: (accepted: boolean) => void;
}) {
  if (!commands?.length) return null;
  return (
    <div className="notice warn automatic">
      <b>These commands can run automatically</b>
      <p>
        Your assistant may run these without another prompt. Review every
        command.
      </p>
      {commands.map(({ file, kind, command }, i) => (
        <div key={i}>
          <small>
            {file} · {kind}
          </small>
          <pre>{command}</pre>
        </div>
      ))}
      {onAccept && (
        <label>
          <input
            type="checkbox"
            checked={accepted}
            onChange={(e) => onAccept(e.target.checked)}
          />
          I approve these automatic commands
        </label>
      )}
    </div>
  );
}

type VerifiedFolder = Scan & {
  repo: string;
  path: string;
  revision: string;
  license: string;
  header_license: string;
  notices: Record<string, string>;
  files: string[];
  scripts: string[];
  warnings: string[];
  token: string;
  update: boolean;
};

function licenseLabel(s: Skill) {
  return s.header_license
    ? s.license + " in the repository, " + s.header_license + " in the skill"
    : s.license;
}

function IndexInstall({
  s,
  agent,
  done,
}: {
  s: Skill;
  agent: string;
  done: (inv: Inventory) => void;
}) {
  const [review, setReview] = useState<VerifiedFolder>();
  const [accepted, setAccepted] = useState(false);
  const [licenseAccepted, setLicenseAccepted] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [failure, setFailure] = useState("");
  if (s.license_review)
    return <p className="notice warn">Can't be installed here: license needs review. Check the pinned source.</p>;
  if (
    !/^[a-z0-9][a-z0-9-]{0,63}$/.test(s.name) ||
    /^(con|nul|aux|prn|com[1-9]|lpt[1-9])$/i.test(s.name)
  )
    return <p>View only. This name cannot be used as an assistant folder.</p>;
  if (!desktop || data.index.sample)
    return (
      <p>
        Installing from the index requires the desktop edition with the full
        index.
      </p>
    );
  if (!targets[agent])
    return <p>Choose Codex, Claude Code or Cursor to check this folder.</p>;
  async function proceed() {
    setWaiting(true);
    try {
      if (review) {
        done(
          await api("install-index", {
            agent,
            token: review.token,
            confirmed: true,
            commandsConfirmed: accepted,
            licenseConfirmed: licenseAccepted,
          }),
        );
      } else {
        setReview(await api("review-index", { agent, id: s.id }));
      }
    } catch (e) {
      setFailure((e as Error).message);
    } finally {
      setWaiting(false);
    }
  }
  if (failure)
    return (
      <div role="alert" className="notice warn">
        <b>Installation blocked</b>
        <p>{failure}</p>
        <a href={safeLink(s.link)} target="_blank" rel="noreferrer">
          Inspect the pinned source ↗
        </a>
      </div>
    );
  return (
    <section className="review">
      {review ? (
        <>
          <h4>
            Review {review.update ? "update" : "installation"} for {agent}
          </h4>
          <p>
            {review.repo} · {review.path}
          </p>
          <p>
            Commit <code>{review.revision}</code>
          </p>
          {review.header_license ? (
            <div className="notice warn">
              <b>Repository license: {review.license}. Skill header: {review.header_license}.</b>
              <p>The header may describe the tool instead of the skill. Check the source before sharing or changing the skill.</p>
              <label>
                <input type="checkbox" checked={licenseAccepted}
                  onChange={(e) => setLicenseAccepted(e.target.checked)} />
                I understand the license difference
              </label>
            </div>
          ) : <p>Verified license · {review.license}</p>}
          {Object.keys(review.notices).length > 0 && (
            <>
              <b>Third-party notices included with this skill</b>
              {Object.entries(review.notices).map(([path, text]) => (
                <details key={path}>
                  <summary>{path}</summary>
                  <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                    {text}
                  </pre>
                </details>
              ))}
            </>
          )}
          <p>
            Destination{" "}
            <code>
              {targets[agent]}/{s.name}
            </code>
          </p>
          <b>Files ({review.files.length})</b>
          <ul>
            {review.files.map((f) => (
              <li key={f}>
                <code>{f}</code>
              </li>
            ))}
          </ul>
          <b>Scripts</b>
          <p>{review.scripts.join(", ") || "None detected"}</p>
          <ScanDetails scan={review} warnings={review.warnings} />
          <b>Warnings</b>
          {review.warnings.length ? (
            review.warnings.map((w) => <p key={w}>{w}</p>)
          ) : (
            <p>None reported</p>
          )}
          <p className="notice warn">
            Passing these checks does not prove this skill is safe. Read the
            source before confirming.
          </p>
          <CommandWarning
            commands={review.commands}
            accepted={accepted}
            onAccept={setAccepted}
          />
        </>
      ) : (
        <p>
          Check the pinned folder and its license on GitHub. You can review the
          files before confirming.
        </p>
      )}
      <button
        className="primary"
        disabled={waiting || (!!review?.commands?.length && !accepted) ||
          (!!review?.header_license && !licenseAccepted)}
        onClick={proceed}
      >
        {waiting
          ? review
            ? "Applying…"
            : "Checking files…"
          : review
            ? review.update
              ? "Confirm update"
              : "Confirm install"
            : "Check files"}
      </button>
    </section>
  );
}

function App({ initial }: { initial: Profile }) {
  const [paper, setPaper] = useState(false);
  const paperButton = useRef<HTMLButtonElement>(null);
  const [p, setP] = useState(initial),
    [page, setPage] = useState(0),
    [q, setQ] = useState(""),
    [cat, setCat] = useState(""),
    [tab, setTab] = useState("All"),
    [mobile, setMobile] = useState(false);
  const [inv, setInv] = useState<Inventory>(),
    [selected, setSelected] = useState<Skill>(),
    [panel, setPanel] = useState(""),
    [message, setMessage] = useState(""),
    [busy, setBusy] = useState(false);
  const [onlineTopic, setOnlineTopic] = useState(""),
    [suggestions, setSuggestions] = useState<string[]>([]);
  const [repo, setRepo] = useState(p.repos[0] || ""),
    [keyword, setKeyword] = useState(""),
    [report, setReport] = useState(""),
    [update, setUpdate] = useState<{
      commits: Record<string, string>;
      release: string;
      date: string;
    } | null>(null);
  const [group, setGroup] = useState(""),
    [batch, setBatch] = useState<string[]>([]),
    [job, setJob] = useState(""),
    [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const [commandsConfirmed, setCommandsConfirmed] = useState(false);
  const [title, setTitle] = useState(""),
    [chosen, setChosen] = useState<string[]>([]);
  const [trial, setTrial] = useState(""),
    [plain, setPlain] = useState(3),
    [assisted, setAssisted] = useState(4);
  const timer = useRef<number>(0);
  function toast(m: string) {
    setMessage(m);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setMessage(""), 4200);
  }
  const latest = useRef(p);
  function save(patch: Partial<Profile>) {
    const value = { ...latest.current, ...patch };
    latest.current = value;
    setP(value);
    persist(value).catch(() =>
      toast("Could not save the profile. Keep this window open."),
    );
  }
  function close() {
    setPanel("");
    setSelected(undefined);
    setError("");
    setJob("");
    setTrial("");
    setCopied(false);
  }
  function go(i: number) {
    close();
    setPaper(false);
    setPage(i);
    setQ("");
    setCat("");
    setTab("All");
    setMobile(false);
    window.scrollTo(0, 0);
  }
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const canInstall = desktop && !!targets[p.agent];
  const inventory = inv?.agent === p.agent ? inv : undefined;
  const installed = useMemo(
    () => inventory?.items.map((i) => i.name) || [],
    [inventory],
  );
  const all = useMemo(() => [...data.rows, ...p.live], [p.live]);
  const rows = useMemo(() => {
    const order = [
      "statistical-power",
      "literature-review",
      "peer-review",
      "critical-code-reviewer",
      "citation-management",
      "hypothesis-generation",
    ];
    const priority = (s: Skill) =>
      order.includes(s.id) ? order.indexOf(s.id) : 100;
    return [...all].sort((a, b) => priority(a) - priority(b)).concat(indexed);
  }, [all]);
  const categories = useMemo(
    () => [...new Set(rows.map((r) => r.cat))],
    [rows],
  );
  const released = useMemo(() => rows.filter((s) => !s.candidate), [rows]);
  const paperRows = useMemo(() => [...released, ...indexed], [released]);
  const byId = useMemo(() => new Map(paperRows.map(s=>[s.id,s])), [paperRows]);
  const get = (key: string) => released.find((s) => s.name === key)!;
  const automatic =
    job === "install"
      ? batch.flatMap((name) =>
          (get(name)?.commands ?? []).map((c) => ({
            ...c,
            file: name + "/" + c.file,
          })),
        )
      : [];
  const saved = useMemo(() => {
    const ids = new Set(p.favorites);
    return rows.filter((s) => ids.has(s.id));
  }, [rows, p.favorites]);
  const searchRows = useMemo(() => {
    const source =
      tab === "Reviewed"
        ? released
        : tab === "Index"
          ? indexed
          : tab === "Candidates"
            ? all.filter((s) => s.candidate)
            : tab === "Saved"
              ? saved
              : rows;
    return cat ? source.filter((s) => s.cat === cat) : source;
  }, [rows, all, released, saved, cat, tab]);
  const query = useDeferredValue(q);
  const filtered = useMemo(
    () => page > 1 ? [] : ranked(searchRows, query, p, installed, page === 1),
    [searchRows, query, p, installed, page],
  );
  const [resultPage, setResultPage] = useState(0);
  const pageSize = 30;
  const pageCount = Math.ceil(filtered.length / pageSize);
  const current = Math.max(0, Math.min(resultPage, pageCount - 1));
  useEffect(() => setResultPage(0), [query, cat, tab, page]);
  function changePage(next: number) {
    setResultPage(next);
    document.getElementById("results")?.scrollIntoView();
  }
  function bookmark(s: Skill) {
    const has = p.favorites.includes(s.id);
    save({
      favorites: has
        ? p.favorites.filter((x) => x !== s.id)
        : [...p.favorites, s.id],
    });
    toast(has ? "Removed from saved skills" : "Saved to My library");
  }
  async function scan() {
    await run(async () => {
      setInv(await api("scan", { agent: p.agent }));
      toast("Personal skills folder checked");
    });
  }
  function review(names: string[], action = "install") {
    setCommandsConfirmed(false);
    const list = [
      ...new Set(
        names.flatMap((n) =>
          n === "grill-me" && !installed.includes("grilling")
            ? ["grilling", n]
            : [n],
        ),
      ),
    ];
    setBatch(action === "undo" ? names : list);
    setJob(action);
    setPanel("review");
    setError("");
    setSelected(undefined);
  }
  async function apply() {
    await run(async () => {
      const source = inventory?.items.find((i) => i.name === batch[0])?.source;
      const result =
        job === "undo" && source
          ? await api("undo-index", { name: batch[0], agent: p.agent, source })
          : await api(job, { names: batch, agent: p.agent, commandsConfirmed });
      setInv(result);
      go(2);
      toast(
        job === "undo"
          ? "Previous folder state restored"
          : "Installed. Reopen your assistant and try a starter prompt.",
      );
    });
  }
  function open(s: Skill) {
    setCopied(false);
    setTrial("");
    setPanel("skill");
    setSelected(s);
    setError("");
  }
  function personalize() {
    setPanel("profile");
  }
  const hero = page === 0;
  const trials = (s: Skill) => p.trials[s.id] || [];
  const groups = { ...sets, ...p.groups };
  function makeGroup(name = "") {
    setTitle(name);
    setChosen(p.groups[name] || []);
    setGroup(name);
    setPanel("group");
  }
  function record(s: Skill) {
    if (!trial.trim()) return;
    save({
      trials: {
        ...p.trials,
        [s.id]: [
          ...trials(s),
          {
            task: trial,
            plain,
            assisted,
            date: new Date().toISOString().slice(0, 10),
          },
        ],
      },
    });
    setTrial("");
    toast("Paired result saved locally");
  }
  function label(s: Skill) {
    return s.indexed
      ? "From the index, not reviewed"
      : s.candidate
        ? "Candidate"
        : "Reviewed";
  }
  function result(s: Skill, why: string[] = [], versions: Skill[] = []) {
    const isSaved = p.favorites.includes(s.id);
    const status = inventory?.items.find((i) => i.name === s.name)?.status;
    return (
      <article key={s.id} className="card">
        <div className="line">
          <Emblem s={s} />
          <span className="category">{s.cat}</span>
          <button
            className="icon end"
            aria-label={
              (isSaved ? "Unsave " : "Save ") + (s.indexed ? s.id : s.name)
            }
            aria-pressed={isSaved}
            onClick={() => bookmark(s)}
          >
            <Bookmark fill={isSaved ? "currentColor" : "none"} size={18} />
          </button>
        </div>
        <h3>
          <button className="link stretch" onClick={() => open(s)}>
            {s.title}
          </button>
        </h3>
        <p className={s.indexed ? "excerpt" : undefined}>{s.desc}</p>
        {s.indexed && <small className="matches">{licenseLabel(s)}</small>}
        {s.license_review && <strong>Can't be installed here: license needs review</strong>}
        {s.indexed && <small className="matches">{s.value_reasons || "No evidence of value recorded"}</small>}
        {s.newerRevision && (
          <small className="matches">
            Newer repository revision in the index
          </small>
        )}
        {!!why.length && (
          <small className="matches">
            Matches {why.slice(0, 4).join(" · ")}
          </small>
        )}
        <div className={s.indexed ? "line base indexed" : "line base"}>
          <span className={"badge " + (s.candidate ? "amber" : "")}>
            {label(s)}
            {!s.candidate && status ? " · " + status : ""}
          </span>
          <small>{s.candidate ? s.repo : s.name}</small>
          <ArrowRight size={17} className="end" />
        </div>
        {versions.length > 0 && (
          <details key={s.id + query} className="versions">
            <summary>
              {versions.length} other matching{" "}
              {versions.length === 1 ? "version" : "versions"}
            </summary>
            {versions.map((version) => (
              <button
                className="link"
                key={version.id}
                onClick={() => open(version)}
              >
                <b>{version.repo}</b>
                <small>{version.path}</small>
              </button>
            ))}
          </details>
        )}
      </article>
    );
  }
  function preferences() {
    return (
      <>
        <h2 id="dialog-title">Make it yours</h2>
        <p>
          Choose your assistant and the topics you want to see first. You can
          change these anytime.
        </p>
        <label>
          Assistant
          <select
            value={p.agent}
            onChange={(e) => {
              setInv(undefined);
              save({ agent: e.target.value });
            }}
          >
            {agents.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </label>
        <small>
          {canInstall
            ? "Personal folder · " + targets[p.agent]
            : "Use file exports for this setup."}
        </small>
        <h4>Areas of interest</h4>
        <div className="wrap">
          {Object.keys(topics).map((t, i) => {
            const Icon = topicIcons[i],
              on = p.interests.includes(t);
            return (
              <button
                key={t}
                aria-pressed={on}
                onClick={() =>
                  save({
                    interests: on
                      ? p.interests.filter((v) => v !== t)
                      : [...p.interests, t],
                  })
                }
              >
                <Icon />
                {t}
                {on && <Check />}
              </button>
            );
          })}
        </div>
        <label>
          Custom topics
          <input
            placeholder="Bayesian inference, grants, debugging…"
            maxLength={200}
            value={p.topics}
            onChange={(e) => save({ topics: e.target.value })}
          />
        </label>
        <p className="hint">
          Personalization stays on this device. Only explicit GitHub requests go
          online.
        </p>
        <button
          className="primary"
          onClick={() => {
            save({ ready: true });
            go(1);
          }}
        >
          Show my recommendations <ArrowRight />
        </button>
      </>
    );
  }
  function collection(name: string, names: string[]) {
    const members = names.flatMap(id=>byId.get(id)??[]),
      found = names.filter((n) => get(n)),
      pending = found.filter((n) => !installed.includes(n));
    return (
      <section className="box" key={name}>
        <div className="line">
          <Layers3 />
          <h3>{name}</h3>
          <small className="end">{members.length} skills</small>
        </div>
        <div className="pills">
          {members.map((s) => (
            <button key={s.id} onClick={() => open(s)}>
              {s.name}{s.indexed ? " · Index" : ""}
            </button>
          ))}
        </div>
        {members.some(s=>s.indexed) && <small>Open each index skill to review it separately. Batch actions cover reviewed skills only.</small>}
        <div className="wrap">
          {canInstall && !!pending.length && (
            <button className="primary" onClick={() => review(pending)}>
              Review install
            </button>
          )}
          <button
            disabled={!found.length}
            onClick={() => download(found, "zip", name)}
          >
            <Download />
            Save ZIP
          </button>
          {Object.hasOwn(p.groups, name) && (
            <button onClick={() => makeGroup(name)}>Edit</button>
          )}
        </div>
      </section>
    );
  }
  const nav = (
    <>
      <div className="brand">
        <span>
          <Compass size={25} />
        </span>
        Skill Finder
      </div>
      <nav>
        {pages.map((name, i) => {
          const Icon = icons[i];
          return (
            <button
              key={name}
              aria-current={page === i ? "page" : undefined}
              onClick={() => go(i)}
            >
              <Icon />
              {name}
              {i === 2 && !!saved.length && (
                <small className="end">{saved.length}</small>
              )}
            </button>
          );
        })}
      </nav>
      <div className="sideBottom">
        <button onClick={() => setPanel("help")}>
          <CircleHelp />
          How it works
        </button>
        <button onClick={personalize}>
          <span className="avatar">{p.agent[0]}</span>
          <span>
            {p.agent}
            <small>{desktop ? "Desktop edition" : "Offline edition"}</small>
          </span>
          <SlidersHorizontal className="end" />
        </button>
      </div>
    </>
  );
  const fail = error && (
    <div role="alert" className="notice warn">
      {error}
    </div>
  );
  return (
    <>
      <aside className={mobile ? "show" : ""}>{nav}</aside>
      {mobile && (
        <button
          className="veil"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <main>
        <div className="top">
          <button
            className="icon mobile"
            aria-label="Menu"
            onClick={() => setMobile(true)}
          >
            <Menu />
          </button>
          <span>{pages[page]}</span>
          <div className="end line">
            <small className="edition">
              <i />
              {desktop ? "Local session" : "Offline edition"}
            </small>
            {desktop && (
              <button
                className="icon"
                aria-label="Quit Skill Finder"
                onClick={() => setPanel("quit")}
              >
                <Power />
              </button>
            )}
            <button className="profile" onClick={personalize}>
              <SlidersHorizontal />
              {p.ready ? "Preferences" : "Personalize"}
            </button>
          </div>
        </div>
        <div className="body">
          {!panel && fail}
          {hero && paper ? (
            <PaperPane rows={paperRows} profile={p} existing={Object.keys(groups)}
              open={open} label={label} license={licenseLabel}
              save={(name, ids)=>save({groups:{...p.groups,[name]:ids}})}
              close={()=>{setPaper(false);requestAnimationFrame(()=>paperButton.current?.focus())}}/>
          ) : hero ? (
            <section className="hero">
              <Landscape />
              <div>
                <h1>Find the right skill.</h1>
                <p>Search by task, publisher or repository.</p>
              </div>
              <div className="search">
                <Search />
                <input
                  aria-label="Search skills"
                  type="search"
                  placeholder="What are you working on?"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                />
              </div>
              <div className="examples">
                Try{" "}
                {["Sample size", "Review a manuscript", "Debug a failure"].map(
                  (x) => (
                    <button
                      key={x}
                      onClick={() => {
                        setQ(x);
                        setCat("");
                        setTab("All");
                      }}
                    >
                      {x}
                    </button>
                  ),
                )}
              </div>
              <div className="paperStart wrap">
                <button ref={paperButton} onClick={()=>setPaper(true)}><BookOpen/>Start from a paper</button>
                <small>PDF or pasted text stays in your browser. Never uploaded or saved.</small>
              </div>
            </section>
          ) : (
            <div className="heading">
              <h1>
                {
                  [
                    "",
                    "Recommended for you",
                    "My library",
                    "Collections",
                    "Settings",
                  ][page]
                }
              </h1>
              <p>
                {
                  [
                    "",
                    "Ranked by your topics, saved skills and feedback. Scanned installations are excluded.",
                    "Saved choices and personal skill folders on this device.",
                    "Download a set together or build a collection of your own.",
                    "Manage your preferences, discovery sources and local data.",
                  ][page]
                }
              </p>
            </div>
          )}
          {page < 2 && !paper && (
            <>
              {page === 1 && !p.ready && (
                <div className="notice">
                  <Sparkles />
                  Choose your interests to personalize this list.
                  <button onClick={personalize}>Get started</button>
                </div>
              )}
              <div className="tools">
                <div className="segments">
                  {["All", "Reviewed", "Index", "Candidates", "Saved"].map(
                    (t) => (
                      <button
                        key={t}
                        aria-pressed={tab === t}
                        onClick={() => setTab(t)}
                      >
                        {t}
                      </button>
                    ),
                  )}
                </div>
                <select
                  aria-label="Filter by category"
                  value={cat}
                  onChange={(e) => setCat(e.target.value)}
                >
                  <option value="">All categories</option>
                  {categories.map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
              <p className="hint snapshot">
                {released.length} reviewed ·{" "}
                {indexed.length.toLocaleString("en-US")} from the index
                {data.index.sample ? " (offline sample)" : ""} · Snapshot{" "}
                {data.index.date}
              </p>
              <div className="line sectionTitle" id="results">
                <h2>
                  {q
                    ? "Search results"
                    : page === 1
                      ? "Your picks"
                      : "Browse skills"}
                </h2>
                <small aria-live="polite">{filtered.length} skills</small>
                {desktop && (
                  <button
                    className="link end"
                    onClick={() => setPanel("discover")}
                  >
                    <Globe />
                    Search GitHub
                  </button>
                )}
              </div>
              {tab === "Candidates" && (
                <p className="hint">
                  Review-only suggestions from{" "}
                  <a href={data.source} target="_blank" rel="noreferrer">
                    issue #2
                  </a>{" "}
                  and your own searches. Upstream files may change.
                </p>
              )}
              {!filtered.length && (
                <div className="box">
                  <h3>
                    {tab === "Saved" ? "No saved matches" : "No matches here"}
                  </h3>
                  <p>
                    Try a shorter phrase or another collection. Use the bookmark
                    icon to save skills.
                  </p>
                  <button onClick={() => go(0)}>Browse all skills</button>
                </div>
              )}
              <div className="grid">
                {filtered
                  .slice(current * pageSize, (current + 1) * pageSize)
                  .map((x) => result(x.s, x.why, x.versions))}
              </div>
              {pageCount > 1 && (
                <nav
                  className="wrap pagination"
                  aria-label="Search results pages"
                >
                  <button
                    disabled={!current}
                    onClick={() => changePage(current - 1)}
                  >
                    Previous
                  </button>
                  <span aria-live="polite">
                    Page {current + 1} of {pageCount}
                  </span>
                  <button
                    disabled={current + 1 >= pageCount}
                    onClick={() => changePage(current + 1)}
                  >
                    Next
                  </button>
                </nav>
              )}
            </>
          )}
          {page === 2 && (
            <>
              <section className="box">
                <div className="line">
                  <Laptop />
                  <h3>{p.agent}</h3>
                  <button className="link end" onClick={personalize}>
                    Change
                  </button>
                </div>
                {canInstall ? (
                  <>
                    <p>
                      Scan {targets[p.agent]} for existing skills. The scan
                      reads files locally and never runs them.
                    </p>
                    <button disabled={busy} onClick={scan}>
                      <RefreshCw />
                      {inventory ? "Rescan folder" : "Scan installed skills"}
                    </button>
                  </>
                ) : (
                  <p>
                    Use ZIP or .skill downloads. Folder scanning and rollback
                    require the desktop edition with a supported local
                    assistant.
                  </p>
                )}
                {inventory && (
                  <>
                    <h4>
                      {inventory.items.length} installed · {inventory.folder}
                    </h4>
                    {inventory.items.map((i) => (
                      <div className="row" key={i.name}>
                        {i.source ? (
                          <span>
                            {i.name} · {i.source.repo}
                          </span>
                        ) : get(i.name) ? (
                          <button
                            className="link"
                            onClick={() => open(get(i.name))}
                          >
                            {i.name}
                          </button>
                        ) : (
                          <span>{i.name}</span>
                        )}
                        <small>{i.status}</small>
                        {i.status === "Update available" && (
                          <button onClick={() => review([i.name])}>
                            Review update
                          </button>
                        )}
                        {i.undo && (
                          <button onClick={() => review([i.name], "undo")}>
                            {i.previous ? "Rollback" : "Undo install"}
                          </button>
                        )}
                      </div>
                    ))}
                    {inventory.missing?.map(({ name, receipt, source }) => {
                      const skill = source
                        ? indexed.find(
                            (s) =>
                              s.name === name &&
                              s.repo.toLowerCase() ===
                                source.repo.toLowerCase() &&
                              s.path === source.path,
                          )
                        : get(name);
                      return (
                        <div className="notice" key={name}>
                          <b>{name} · Folder missing</b>
                          <p>
                            {source
                              ? source.repo + "/" + source.path
                              : "Reviewed package"}
                          </p>
                          <div className="wrap">
                            {skill && (
                              <button onClick={() => open(skill)}>
                                Review reinstall
                              </button>
                            )}
                            <button
                              disabled={busy}
                              onClick={() => {
                                if (
                                  window.confirm(
                                    "Clear the installation record and undo history for " +
                                      name +
                                      "? This leaves saved files on disk.",
                                  )
                                ) {
                                  run(async () =>
                                    setInv(
                                      await api("clear-missing", {
                                        agent: p.agent,
                                        name,
                                        receipt,
                                      }),
                                    ),
                                  );
                                }
                              }}
                            >
                              Clear record
                            </button>
                          </div>
                        </div>
                      );
                    })}
                    <p className="hint">
                      An existing copy shares a folder name with a release. Same
                      files means a byte match. Only unchanged installations
                      managed here can be updated or undone.
                    </p>
                    {installed.includes("grill-me") &&
                      !installed.includes("grilling") && (
                        <div className="notice warn">
                          grill-me needs grilling.{" "}
                          <button onClick={() => open(get("grilling"))}>
                            View dependency
                          </button>
                        </div>
                      )}
                    {installed.includes("grill-me") &&
                      installed.includes("grilling") && (
                        <div className="notice">
                          grill-me is a shortcut to grilling. Both start the
                          same interview.
                        </div>
                      )}
                  </>
                )}
              </section>
              <h2>Saved skills · {saved.length}</h2>
              {saved.length ? (
                <div className="grid">{saved.map((s) => result(s))}</div>
              ) : (
                <p>Bookmark skills in Discover to keep them here.</p>
              )}
            </>
          )}
          {page === 3 && (
            <>
              <button className="primary" onClick={() => makeGroup()}>
                <Plus />
                New collection
              </button>
              <div className="collections">
                {Object.entries(groups).map(([name, names]) =>
                  collection(name, names),
                )}
              </div>
            </>
          )}
          {page === 4 && (
            <>
              <section className="box">
                <h3>Your profile</h3>
                <p>
                  {p.agent} ·{" "}
                  {[...p.interests, p.topics].filter(Boolean).join(", ") ||
                    "No topics selected"}
                </p>
                <button onClick={personalize}>Edit preferences</button>
              </section>
              <section className="box">
                <h3>Catalog and discovery</h3>
                <p>
                  {released.length} packaged skills ·{" "}
                  {data.rows.length - released.length} candidates from{" "}
                  {data.date} · {p.live.length} live candidates
                </p>
                <p>
                  {indexed.length.toLocaleString("en-US")} indexed skills ·{" "}
                  {data.index.date}
                  {data.index.sample ? " (offline sample)" : ""}
                </p>
                {desktop ? (
                  <>
                    <div className="wrap">
                      <button
                        disabled={busy}
                        onClick={() =>
                          run(async () => {
                            setUpdate(await api("refresh"));
                          })
                        }
                      >
                        <RefreshCw />
                        Check GitHub for updates
                      </button>
                      <button
                        disabled={busy}
                        onClick={() =>
                          run(async () => {
                            const d = await api("picks");
                            const list = (d.rows as Skill[]).filter(
                              (s) =>
                                !all.some(
                                  (r) => r.name === s.name && r.repo === s.repo,
                                ),
                            );
                            save({ live: [...list, ...p.live].slice(0, 200) });
                            toast(
                              "Issue #" +
                                d.number +
                                " · " +
                                list.length +
                                " new candidates added",
                            );
                          })
                        }
                      >
                        Refresh shortlist
                      </button>
                      <button onClick={() => setPanel("discover")}>
                        <Globe />
                        Search GitHub
                      </button>
                    </div>
                    {update && (
                      <div className="notice">
                        <div>
                          Latest release · {update.release} · {update.date}
                          <br />
                          {
                            released.filter(
                              (s) =>
                                s.commit &&
                                update.commits[s.name] &&
                                update.commits[s.name] !== s.commit,
                            ).length
                          }{" "}
                          tracked revisions differ on main. Open an updated app
                          bundle to review and apply packaged changes.
                          <br />
                          <a
                            href="https://github.com/maxwellkonnaris/skill-library/releases"
                            target="_blank"
                            rel="noreferrer"
                          >
                            View releases ↗
                          </a>
                        </div>
                      </div>
                    )}
                    <label>
                      Repository shortlist
                      <textarea
                        value={p.repos.join("\n")}
                        rows={5}
                        onChange={(e) =>
                          save({
                            repos: e.target.value.split("\n").slice(0, 20),
                          })
                        }
                      />
                    </label>
                    <small>
                      One owner/repository per line. You choose when to check
                      each source.
                    </small>
                  </>
                ) : (
                  <p>
                    Open the desktop edition for live searches and managed
                    installs.{" "}
                    <a
                      href="https://github.com/maxwellkonnaris/skill-library/releases"
                      target="_blank"
                      rel="noreferrer"
                    >
                      View releases ↗
                    </a>
                  </p>
                )}
              </section>
              <section className="box">
                <h3>Privacy and licenses</h3>
                <p>
                  {desktop
                    ? "Your settings, ratings and installation history stay in ~/.skill-finder/library.sqlite3. Local GitHub searches request public repository files. Only the explicit topic search sends your search term to GitHub."
                    : "Preferences use this browser’s local storage when available. Keeping the file at the same path helps preserve your settings."}
                </p>
                <button onClick={() => setPanel("about")}>
                  Open-source notices
                </button>
              </section>
            </>
          )}
        </div>
      </main>
      {panel && (
        <Modal close={close}>
          {panel === "profile" && preferences()}
          {panel === "group" && (
            <>
              <h2 id="dialog-title">
                {group ? "Edit collection" : "New collection"}
              </h2>
              <label>
                Collection name
                <input
                  maxLength={42}
                  value={title}
                  disabled={!!group}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <div className="checks">
                {p.groups[group]?.map(id=>byId.get(id)?.indexed && (
                  <label key={id}>
                    <input type="checkbox" checked={chosen.includes(id)}
                      onChange={e=>setChosen(e.target.checked?[...chosen,id]:chosen.filter(n=>n!==id))}/>
                    {byId.get(id)?.name} · Index
                  </label>
                ))}
                {released.map((s) => (
                  <label key={s.name}>
                    <input
                      type="checkbox"
                      checked={chosen.includes(s.name)}
                      onChange={(e) =>
                        setChosen(
                          e.target.checked
                            ? [...chosen, s.name]
                            : chosen.filter((n) => n !== s.name),
                        )
                      }
                    />
                    {s.name}
                  </label>
                ))}
              </div>
              <button
                className="primary"
                disabled={
                  !chosen.length ||
                  !title.trim() ||
                  (!group && Object.hasOwn(groups, title.trim()))
                }
                onClick={() => {
                  save({
                    groups: {
                      ...p.groups,
                      [title.trim()]:
                        chosen.includes("grill-me") &&
                        !chosen.includes("grilling")
                          ? [...chosen, "grilling"]
                          : chosen,
                    },
                  });
                  close();
                }}
              >
                Save collection
              </button>
            </>
          )}
          {panel === "discover" && (
            <>
              <h2 id="dialog-title">Search GitHub</h2>
              <p>
                Read up to 20 skill descriptions from a public MIT or Apache-2.0
                repository. Matches stay separate from installable releases.
              </p>
              <details>
                <summary>Find repositories by topic</summary>
                <label>
                  Public search term
                  <input
                    maxLength={80}
                    value={onlineTopic}
                    onChange={(e) => setOnlineTopic(e.target.value)}
                  />
                </label>
                <button
                  disabled={busy || onlineTopic.trim().length < 2}
                  onClick={() =>
                    run(async () => {
                      const items = await api("repositories", {
                        query: onlineTopic,
                      });
                      setSuggestions(items);
                      setReport("");
                      if (!items.length)
                        setError(
                          "No compatible repositories in the first 12 results.",
                        );
                    })
                  }
                >
                  Send topic to GitHub
                </button>
                <div className="pills">
                  {suggestions.map((name) => (
                    <button key={name} onClick={() => setRepo(name)}>
                      {name}
                    </button>
                  ))}
                </div>
              </details>
              <label>
                Public repository
                <input
                  list="repos"
                  value={repo}
                  onChange={(e) => setRepo(e.target.value)}
                  placeholder="owner/repository"
                />
              </label>
              <datalist id="repos">
                {p.repos.map((r, i) => (
                  <option value={r} key={i} />
                ))}
              </datalist>
              <label>
                Prioritize paths containing
                <input
                  value={keyword}
                  onChange={(e) => setKeyword(e.target.value)}
                  placeholder="Optional keywords"
                />
              </label>
              <button
                className="primary"
                disabled={busy || !repo.trim()}
                onClick={() =>
                  run(async () => {
                    const d = await api("discover", {
                      repo: repo.trim(),
                      query: keyword,
                    });
                    const raw = d.rows as Skill[];
                    const fresh = raw.filter(
                      (v) =>
                        !data.rows.some(
                          (r) =>
                            r.repo.toLowerCase() === v.repo.toLowerCase() &&
                            r.name === v.name,
                        ),
                    );
                    const old = p.live.filter(
                      (s) => !fresh.some((v) => v.id === s.id),
                    );
                    save({ live: [...fresh, ...old].slice(0, 200) });
                    setReport(
                      "Read " +
                        (d.checked - d.failed) +
                        " of " +
                        d.total +
                        " skill files. " +
                        fresh.length +
                        " candidates added or refreshed. " +
                        (raw.length - fresh.length) +
                        " already in the catalog. " +
                        d.failed +
                        " requests failed." +
                        (d.truncated ? " GitHub truncated this tree." : ""),
                    );
                  })
                }
              >
                {busy ? "Checking repository…" : "Check repository"}
              </button>
              {report && (
                <div className="notice">
                  {report}
                  <button
                    onClick={() => {
                      go(0);
                      setTab("Candidates");
                      if (p.live.some((s) => s.cat === "Live discovery"))
                        setCat("Live discovery");
                    }}
                  >
                    View candidates
                  </button>
                </div>
              )}
              <p className="hint">
                GitHub receives repository and file requests. Topic searches
                send only the term you enter. No personal token or background
                scans. Public API rate limits apply.
              </p>
            </>
          )}
          {panel === "review" && (
            <>
              <h2 id="dialog-title">
                {job === "undo"
                  ? "Restore previous state"
                  : "Review installation"}
              </h2>
              <p>
                {job === "undo"
                  ? "Move the current managed copy into local history. Restore the previous version if present."
                  : "Only these packaged folders will be written. Existing independent copies and local edits block this operation."}
              </p>
              <p>
                <b>{p.agent}</b> · {targets[p.agent]}
              </p>
              {batch.map((n) => {
                const source = inventory?.items.find(
                  (i) => i.name === n,
                )?.source;
                if (job === "undo" && source)
                  return (
                    <section className="review" key={n}>
                      <b>{n}</b> · {source.repo}
                      <p>{source.path}</p>
                      <p>
                        Installed commit <code>{source.revision}</code>
                      </p>
                    </section>
                  );
                const s = get(n);
                return (
                  <section className="review" key={n}>
                    <b>{n}</b> · {s.license}
                    <p>
                      {notes[n] ||
                        s.needs ||
                        "Review the instructions for tool requirements."}
                    </p>
                    <small>
                      {s.scripts?.length || 0} script files · {s.flags.length}{" "}
                      review notes
                    </small>
                    {s.flags.map((f) => (
                      <p className="hint" key={f}>
                        {f}
                      </p>
                    ))}
                    <ScanDetails scan={s} warnings={s.flags} />
                    <Preview s={s} />
                  </section>
                );
              })}
              <CommandWarning
                commands={automatic}
                accepted={commandsConfirmed}
                onAccept={setCommandsConfirmed}
              />
              <div className="wrap">
                <button
                  className="primary"
                  disabled={busy || (!!automatic.length && !commandsConfirmed)}
                  onClick={apply}
                >
                  {job === "undo"
                    ? "Confirm restore"
                    : "Install " +
                      batch.length +
                      " skill" +
                      (batch.length === 1 ? "" : "s")}
                </button>
                <button onClick={close}>Cancel</button>
              </div>
            </>
          )}
          {panel === "quit" && (
            <>
              <h2 id="dialog-title">End this session?</h2>
              <p>Your library and preferences are saved locally.</p>
              <button
                className="primary"
                onClick={async () => {
                  await api("quit");
                  document.body.textContent =
                    "Skill Finder closed. You can close this tab.";
                }}
              >
                Quit Skill Finder
              </button>
            </>
          )}
          {panel === "about" && (
            <>
              <h2 id="dialog-title">Open-source notices</h2>
              <p>Each exported skill includes its own license.</p>
              <pre>{data.credits}</pre>
            </>
          )}
          {panel === "help" && (
            <>
              <h2 id="dialog-title">How Skill Finder works</h2>
              <h4>1. Describe a task</h4>
              <p>
                Enter a task or a publisher. Use <code>repo:owner/name</code> to
                search one repository. Saved items and ratings can reorder close
                matches.
              </p>
              <h4>2. Check the requirements</h4>
              <p>
                Open a card to inspect scripts, license, source and
                dependencies. Only Reviewed skills include packages. Index
                entries and candidates are third-party references for review.
              </p>
              <h4>3. Add it to your assistant</h4>
              <p>
                {canInstall
                  ? "Review the installation and confirm the folder. Use My library for rollback. "
                  : ""}
                For manual installation, unzip the ZIP in a temporary folder.
                Review the files before copying the named folder to{" "}
                {targets[p.agent] || "your assistant’s skills directory"}. Keep
                any existing copies. If your assistant accepts .skill uploads,
                use that option instead.
              </p>
              <p>
                Reopen the assistant, check that it recognizes the skill and try
                the example prompt.
              </p>
              <button onClick={() => go(4)}>Settings and licenses</button>
            </>
          )}
          {panel === "skill" &&
            selected &&
            (() => {
              const s = selected,
                rating = p.ratings[s.id],
                local = inventory?.items.find((i) => i.name === s.name),
                history = trials(s);
              if (s.indexed)
                return (
                  <>
                    <span className="badge amber">{label(s)}</span>
                    <h2 id="dialog-title">{s.name}</h2>
                    <p>{s.desc}</p>
                    <div className="wrap">
                      <a
                        href={safeLink(s.link)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {s.repo} <ArrowUpRight />
                      </a>
                      <button
                        onClick={() => bookmark(s)}
                        aria-pressed={p.favorites.includes(s.id)}
                      >
                        <Bookmark />
                        {p.favorites.includes(s.id) ? "Saved" : "Save"}
                      </button>
                    </div>
                    <IndexInstall
                      key={s.id}
                      s={s}
                      agent={p.agent}
                      done={(result) => {
                        setInv(result);
                        go(2);
                        toast(
                          "Installed from the index. Reopen your assistant.",
                        );
                      }}
                    />
                    <h4>Source and requirements</h4>
                    <code>{s.path}</code>
                    <p>
                      {s.cat} · {licenseLabel(s)} · {s.stars?.toLocaleString()}{" "}
                      repository stars · Last push {s.pushed}
                    </p>
                    <p>{s.needs || "No requirements recorded."}</p>
                    {s.scripts?.length ? (
                      <details>
                        <summary>Indexed scripts ({s.scripts.length})</summary>
                        {s.scripts.map((file) => (
                          <p key={file}>
                            <code>{file}</code>
                          </p>
                        ))}
                      </details>
                    ) : null}
                    <p className="hint">
                      Format check {s.score}/100 · Snapshot {data.index.date}
                    </p>
                    <p>{s.value_reasons || "No evidence of value recorded"}</p>
                  </>
                );
              return (
                <>
                  <div className="line">
                    <Emblem s={s} />
                    <span className="category">{s.cat}</span>
                    <span className={"badge " + (s.candidate ? "amber" : "")}>
                      {label(s)}
                    </span>
                  </div>
                  <h2 id="dialog-title">{s.title}</h2>
                  <code>{s.name}</code>
                  <p>{s.desc}</p>
                  {s.newerRevision && (
                    <p className="notice warn">
                      <a
                        href={safeLink(s.newerRevision.link)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Newer repository revision in the index ·{" "}
                        {s.newerRevision.pushed}
                      </a>
                      The skill itself may be unchanged. Downloads and installs
                      use the reviewed copy.
                    </p>
                  )}
                  <div className="wrap">
                    {!s.candidate && (
                      <>
                        {canInstall &&
                          (!local || local.status === "Update available") && (
                            <button
                              className="primary"
                              onClick={() => review([s.name])}
                            >
                              <FolderOpen />
                              {local ? "Review update" : "Review install"}
                            </button>
                          )}
                        <button
                          className={canInstall ? "" : "primary"}
                          onClick={() => download([s.name])}
                        >
                          <Download />
                          Save ZIP
                        </button>
                        <button onClick={() => download([s.name], "skill")}>
                          Save .skill
                        </button>
                      </>
                    )}
                    <button
                      onClick={() => bookmark(s)}
                      aria-pressed={p.favorites.includes(s.id)}
                    >
                      <Bookmark />
                      {p.favorites.includes(s.id) ? "Saved" : "Save"}
                    </button>
                  </div>
                  {!s.candidate && (
                    <details>
                      <summary>How to use this with {p.agent}</summary>
                      <p>
                        {targets[p.agent] ? (
                          <>
                            Review the files, then extract the ZIP and copy the{" "}
                            <code>{s.name}</code> folder into{" "}
                            <code>{targets[p.agent]}</code>. Keep any existing
                            copy.{" "}
                            {canInstall
                              ? "The review button handles this for a new installation."
                              : ""}
                          </>
                        ) : (
                          "Check whether your assistant accepts .skill uploads. For a folder-based assistant, extract the ZIP and add the named folder to its skills directory."
                        )}{" "}
                        Reopen the assistant and verify that it recognizes the
                        skill before using the prompt.
                      </p>
                      <p>
                        ZIP and .skill contain the same files. Additional tools
                        and companion skills may be required.
                      </p>
                    </details>
                  )}
                  {local && (
                    <div className="notice">
                      In {p.agent} · {local.status}
                      {s.candidate && " · Same name, verify publisher."}
                    </div>
                  )}
                  {s.candidate &&
                    rows.some(
                      (other) => other.id !== s.id && other.name === s.name,
                    ) && (
                      <div className="notice">
                        Another entry uses this name. Compare publishers,
                        requirements and source files before choosing one.
                      </div>
                    )}
                  {s.candidate && (
                    <div className="notice warn">
                      Review only. The upstream folder and its license need
                      independent verification. No package was installed.
                      {s.shortlistIndexId && desktop && (
                        <button
                          onClick={() => {
                            const match = indexed.find(
                              (item) => item.id === s.shortlistIndexId,
                            );
                            if (match) open(match);
                          }}
                        >
                          Open pinned index entry
                        </button>
                      )}
                    </div>
                  )}
                  <div className="prompt">
                    <div className="line">
                      <b>Starter prompt</b>
                      <button
                        className="link end"
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(s.prompt);
                            setCopied(true);
                          } catch {
                            setError("Select the prompt and copy it manually.");
                          }
                        }}
                      >
                        <Copy />
                        {copied ? "Copied" : "Copy"}
                      </button>
                    </div>
                    <p>{s.prompt}</p>
                  </div>
                  <h4>Requirements and source</h4>
                  <p>
                    {s.needs ||
                      (!notes[s.name]
                        ? "No environment requirements recorded here. Check the source before use."
                        : "")}
                    {notes[s.name] && " " + notes[s.name]}
                  </p>
                  <div className="line">
                    <a href={safeLink(s.link)} target="_blank" rel="noreferrer">
                      {s.repo} <ArrowUpRight />
                    </a>
                    <span className="badge">{s.license}</span>
                    <small>{s.pushed}</small>
                  </div>
                  {related[s.name] && (
                    <div className="pills">
                      {related[s.name].filter(get).map((n) => (
                        <button key={n} onClick={() => open(get(n))}>
                          {n} <ChevronRight />
                        </button>
                      ))}
                    </div>
                  )}
                  {s.candidate ? (
                    <>
                      <h4>Evidence behind the suggestion</h4>
                      <p>
                        {s.stars !== undefined &&
                          s.stars.toLocaleString() + " repository stars · "}
                        {s.lines && s.lines + " lines in SKILL.md · "}
                        {s.fit}/100 discovery fit for the original search.
                      </p>
                      {s.lists_repo && (
                        <p>
                          {s.lists_repo.length} lists mention this repository.{" "}
                          {s.lists_skill?.length || 0} point to the skill.
                        </p>
                      )}
                      <p>
                        {s.collectionStudy ? (
                          <a
                            href={safeLink(s.collectionStudy)}
                            target="_blank"
                            rel="noreferrer"
                          >
                            Collection-level study ↗
                          </a>
                        ) : (
                          "No individual benchmark attached."
                        )}{" "}
                        Stars and collection results do not measure this skill’s
                        effect.
                      </p>
                    </>
                  ) : (
                    <>
                      <ScanDetails scan={s} warnings={s.flags} />
                      <CommandWarning commands={s.commands} />
                      <Preview key={s.id} s={s} />
                    </>
                  )}
                  {s.flags.length > 0 && (
                    <details>
                      <summary>{s.flags.length} review notes</summary>
                      {s.flags.map((f) => (
                        <p className="hint" key={f}>
                          {f}
                        </p>
                      ))}
                    </details>
                  )}
                  <div className="line vote">
                    Useful for your work?
                    {[1, -1].map((v) => (
                      <button
                        key={v}
                        aria-pressed={rating === v}
                        aria-label={v === 1 ? "Useful" : "Less useful"}
                        onClick={() =>
                          save({
                            ratings: {
                              ...p.ratings,
                              [s.id]: rating === v ? 0 : v,
                            },
                          })
                        }
                      >
                        {v > 0 ? <ThumbsUp /> : <ThumbsDown />}
                      </button>
                    ))}
                  </div>
                  <details>
                    <summary>
                      Compare results with and without this skill (
                      {history.length})
                    </summary>
                    <p>
                      Run the same prompt twice in fresh chats with the same
                      model and context. Enable only this skill for one run.
                      Score both against a criterion you choose, from 1 (poor)
                      to 5 (excellent).
                    </p>
                    <label>
                      Task and criterion
                      <input
                        maxLength={180}
                        value={trial}
                        placeholder="e.g. Review a diff · known defects caught"
                        onChange={(e) => setTrial(e.target.value)}
                      />
                    </label>
                    <div className="wrap">
                      {["Without", "With"].map((n, i) => (
                        <label key={n}>
                          {n}
                          <select
                            value={i ? assisted : plain}
                            onChange={(e) =>
                              (i ? setAssisted : setPlain)(
                                Number(e.target.value),
                              )
                            }
                          >
                            {[1, 2, 3, 4, 5].map((v) => (
                              <option key={v}>{v}</option>
                            ))}
                          </select>
                        </label>
                      ))}
                      <button
                        disabled={!trial.trim()}
                        onClick={() => record(s)}
                      >
                        Log pair
                      </button>
                    </div>
                    {history.map((t, i) => (
                      <p className="hint" key={i}>
                        {t.date} · {t.task} · {t.plain} → {t.assisted}
                      </p>
                    ))}
                    {!!history.length && (
                      <p>
                        Higher with the skill in{" "}
                        {history.filter((t) => t.assisted > t.plain).length} of{" "}
                        {history.length} pairs. These are your own ratings.
                      </p>
                    )}
                  </details>
                </>
              );
            })()}
          {fail}
        </Modal>
      )}
      {message && (
        <div role="status" className="toast">
          {message}
        </div>
      )}
    </>
  );
}
if (desktop) setInterval(() => api("ping").catch(() => {}), 30000);
prepareIndex(indexed);
load().then((p) =>
  createRoot(document.getElementById("root")!).render(<App initial={p} />),
);
