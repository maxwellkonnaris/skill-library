import { useEffect, useMemo, useRef, useState } from "react";
import { BookOpen, Copy, FileText, Plus, X } from "lucide-react";
import type { Skill, Profile } from "./search.ts";
import { readPDF } from "./pdf.ts";
import {
  addTopic,
  bodyPages,
  goals,
  paperPrompt,
  recommend,
  references,
  topicsFor,
  type Topic,
} from "./paper.ts";

type Props = {
  rows: Skill[];
  profile: Profile;
  existing: string[];
  save: (name: string, ids: string[]) => void;
  open: (s: Skill) => void;
  close: () => void;
  license: (s: Skill) => string;
  label: (s: Skill) => string;
};

export default function PaperPane({
  rows,
  profile,
  existing,
  save,
  open,
  close,
  license,
  label,
}: Props) {
  const [text, setText] = useState("");
  const [pages, setPages] = useState<string[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [custom, setCustom] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [name, setName] = useState("");
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [fallback, setFallback] = useState("");
  const [drag, setDrag] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  const active = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
    return () => active.current?.abort();
  }, []);
  const sources = useMemo(() => references(pages), [pages]);
  const { suggestions, unmatched } = useMemo(
    () => recommend(topics, rows, profile),
    [topics, rows, profile],
  );
  const selected = suggestions.filter((s) => picked.includes(s.skill.id));
  function reset() {
    active.current?.abort();
    setProgress("");
    setPicked([]);
    setTopics([]);
    setPages([]);
    setName("");
    setError("");
    setText("");
    setCustom("");
    setNotice("");
    setFallback("");
  }
  function analyze(raw: string[], pasted: boolean) {
    const body = bodyPages(raw);
    setPages(body);
    setTopics(topicsFor(body, pasted));
  }
  async function choose(pdf?: File) {
    if (!pdf) return;
    reset();
    const request = new AbortController();
    active.current = request;
    try {
      const raw = await readPDF(pdf, setProgress, request.signal);
      if (!request.signal.aborted) analyze(raw, false);
    } catch (e) {
      if (!request.signal.aborted)
        setError(
          (e instanceof Error &&
          /^(Choose a PDF|No readable text|This PDF)/.test(e.message)
            ? e.message
            : "This PDF could not be read.") +
            " Paste the abstract or other text below.",
        );
    } finally {
      if (!request.signal.aborted) setProgress("");
    }
  }
  function update(next: Topic[]) {
    setTopics(next);
    setNotice("");
    setFallback("");
  }
  const duplicate = existing.includes(name.trim());
  return (
    <section className="paperPane" aria-label="Start from a paper">
      <div className="wrap">
        <h2 tabIndex={-1} ref={heading}>
          Start from a paper
        </h2>
        <button className="end" onClick={close}>
          <X />
          Close paper
        </button>
      </div>
      <p className="privacy">
        Read locally in this browser. Your paper and its text are never uploaded
        or saved. Only the skills you choose to save go into a collection.
      </p>
      {!pages.length ? (
        <>
          <div
            className={"dropPaper" + (drag ? " dragging" : "")}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDrag(false);
              void choose(e.dataTransfer.files[0]);
            }}
          >
            <FileText aria-hidden="true" />
            <strong>Drop a PDF here</strong>
            <small>Up to 50 MB and 300 pages</small>
            <input
              hidden
              type="file"
              accept=".pdf,application/pdf"
              ref={file}
              aria-label="Paper PDF"
              onChange={(e) => {
                void choose(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <button className="primary" onClick={() => file.current?.click()}>
              Choose PDF
            </button>
          </div>
          <div role="status">{progress}</div>
          {error && (
            <p className="notice warn" role="alert">
              {error}
            </p>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (text.trim()) {
                reset();
                analyze([text], true);
              }
            }}
          >
            <label>
              Or paste an abstract or other text
              <textarea
                rows={5}
                autoComplete="off"
                spellCheck={false}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </label>
            <button disabled={!text.trim()}>
              <BookOpen />
              Find skills
            </button>
          </form>
        </>
      ) : (
        <>
          <div className="wrap">
            <h3>Topics and methods</h3>
            <button className="end" onClick={reset}>
              Choose another paper
            </button>
          </div>
          {!topics.length && (
            <p>
              No matching topics found. Add a topic or browse the general
              suggestions below.
            </p>
          )}
          <div className="topicChips">
            {topics.map((t) => (
              <div key={t.label}>
                <div className="wrap">
                  <details>
                    <summary>
                      {t.label}, {t.count} {t.count === 1 ? "match" : "matches"}
                    </summary>
                    <p>
                      {t.words.length
                        ? "Matched words · " + t.words.join(", ")
                        : "No matching words"}
                    </p>
                  </details>
                  <button
                    aria-label={"Remove " + t.label}
                    onClick={() => update(topics.filter((x) => x !== t))}
                  >
                    <X />
                  </button>
                </div>
                <small>
                  {t.quote ? (
                    <>
                      <b>Page {t.page}</b> · {t.quote}
                    </>
                  ) : (
                    "Added by you. No matching sentence in the paper."
                  )}
                </small>
              </div>
            ))}
          </div>
          <form
            className="wrap"
            onSubmit={(e) => {
              e.preventDefault();
              const t = addTopic(pages, custom);
              if (!t || topics.length >= 7) return;
              if (
                topics.some(
                  (x) => x.label.toLowerCase() === t.label.toLowerCase(),
                )
              ) {
                setNotice("That topic is already included.");
                return;
              }
              update([...topics, t]);
              setCustom("");
            }}
          >
            <input
              aria-label="New topic"
              placeholder="Add a topic or method"
              maxLength={70}
              autoComplete="off"
              value={custom}
              onChange={(e) => setCustom(e.target.value)}
            />
            <button disabled={!custom.trim() || topics.length >= 7}>
              <Plus />
              Add topic
            </button>
            {topics.length === 7 && (
              <small>Remove a topic to add another.</small>
            )}
          </form>
          {!!(
            sources.links.length ||
            sources.plain.length ||
            sources.ids.length
          ) && (
            <div className="paperSources">
              <h3>Code and data</h3>
              {sources.links.map((link) => (
                <a
                  key={link}
                  href={link}
                  rel="noopener noreferrer"
                  target="_blank"
                >
                  {link}
                </a>
              ))}
              {sources.plain.map((link) => (
                <p key={link}>{link}</p>
              ))}
              <p>{sources.ids.join(" · ")}</p>
            </div>
          )}
          <p className="notice">
            These suggestions come from words in the paper. They do not judge
            its quality.
          </p>
          <div className="paperGoals">
            {goals.map((goal) => (
              <section key={goal} aria-label={goal}>
                <h3>{goal}</h3>
                {suggestions
                  .filter((s) => s.goal === goal)
                  .map(({ skill: s, reason }) => (
                    <article key={s.id}>
                      <input
                        type="checkbox"
                        aria-label={"Choose " + s.name}
                        checked={picked.includes(s.id)}
                        onChange={(e) => {
                          setPicked(
                            e.target.checked
                              ? [...selected.map((x) => x.skill.id), s.id]
                              : picked.filter((id) => id !== s.id),
                          );
                          setFallback("");
                          setNotice("");
                        }}
                      />
                      <div>
                        <button className="link" onClick={() => open(s)}>
                          {s.name}
                        </button>
                        <p>{reason}</p>
                        <small>
                          {s.repo} · {license(s)}
                        </small>
                        <div>
                          <span
                            className={"badge " + (s.indexed ? "amber" : "")}
                          >
                            {label(s)}
                          </span>
                        </div>
                        {s.license_review && (
                          <strong>
                            Can't be installed here: license needs review
                          </strong>
                        )}
                      </div>
                    </article>
                  ))}
                {unmatched
                  .filter((t) => t.goal === goal)
                  .map((t) => (
                    <p key={t.label}>
                      {t.label} · <small>No good match in the index</small>
                    </p>
                  ))}
                {!unmatched.some((t) => t.goal === goal) &&
                  !suggestions.some((s) => s.goal === goal) && (
                    <small>No good match in the index</small>
                  )}
              </section>
            ))}
          </div>
          <div className="box">
            <div className="wrap">
              <h3>{selected.length} selected</h3>
              <button
                disabled={!selected.length}
                onClick={async () => {
                  const prompt = paperPrompt(selected);
                  try {
                    await navigator.clipboard.writeText(prompt);
                    setNotice("Prompt copied.");
                  } catch {
                    setFallback(prompt);
                  }
                }}
              >
                <Copy />
                Copy prompt
              </button>
            </div>
            {fallback && (
              <textarea
                rows={6}
                aria-label="Copy this prompt"
                readOnly
                value={fallback}
                onFocus={(e) => e.target.select()}
              />
            )}
            <div className="wrap">
              <input
                autoComplete="off"
                aria-label="Collection name"
                placeholder="Collection name"
                value={name}
                maxLength={42}
                onChange={(e) => setName(e.target.value)}
              />
              <button
                className="primary"
                disabled={!selected.length || !name.trim() || duplicate}
                onClick={() => {
                  save(
                    name.trim(),
                    selected.map((s) => s.skill.id),
                  );
                  setName("");
                  setNotice("Saved in Collections.");
                }}
              >
                Save collection
              </button>
            </div>
            {duplicate && <small>Choose a different collection name.</small>}
          </div>
          <p role="status">{notice}</p>
        </>
      )}
    </section>
  );
}
