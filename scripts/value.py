"""Derive catalog signals from stored metadata without reading skill files."""

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml


def original_path(path):
    original = re.sub(r"(^|/)i18n/[^/]+/", r"\1", path, count=1)
    return original if original != path else None


# Match whole words, preferring the skill name.
LABELS = {
    "Security and privacy": "security cybersecurity malware vulnerability vulnerabilities threat threats pentest incident forensics forensic authentication oauth secrets encryption ransomware phishing privacy soc siem cryptography",
    "Health and medicine": "clinical medical medicine patient patients diagnosis diagnostic healthcare disease treatment therapy pharmaceutical pharmacy nursing physician hospital oncology surgery drug drugs",
    "Biological interpretation": "biology biological molecular genomic genomics sequencing protein dna rna gene genes phylogenetics ecology organism species cell cells bioinformatics",
    "Statistics and study design": "statistics statistical regression bayesian hypothesis randomized causal experiment experiments sampling probability variance correlation biostatistics",
    "Literature and citations": "literature citation citations references bibliography pubmed arxiv preprint manuscript manuscripts",
    "Research strategy": "research researcher scientific science laboratory qualitative survey surveys interview interviews",
    "Agents and automation": "agent agents agentic subagent subagents assistant assistants prompt prompts prompting llm llms mcp automation automate chatbot rag embeddings langchain copilot codex claude",
    "Software development": "github gitlab repository repositories repo compiler sdk cli terminal dependencies debugger backend frontend coding rust java android ios swift kotlin golang nodejs javascript npm bash shell algorithm algorithms refactoring runtime frameworks microservices codebase pullrequest",
    "Operations": "linux azure aws gcp cluster terraform containers deployment deployments servers escalation production networking dns observability logging metrics reliability infrastructure kubernetes pipelines nginx devops",
    "Business and marketing": "market markets ads advertising ecommerce customers branding pricing audience growth outreach startup startups strategy linkedin newsletter social conversion launch competitors competitor hiring recruiting",
    "Finance and law": "trading stocks equity valuation fiscal banking payment payments budget revenue invoice invoices regulatory regulation lawyer patent litigation securities",
    "Documents and media": "illustration photography podcast camera visual graphics illustrator artwork storyboard rendering film music images diagrams diagram charts docs documentation reports",
    "Data and AI": "datasets visualization neural models interpretability modeling tensors inference prediction predictive classifier queries tables etl postgres sqlite mysql schema schemas analysis analytics pandas",
    "Writing and editing": "draft drafting rewrite fiction narrative prose stories story publishing blog articles author language proofreading editorial scriptwriting",
    "Planning and workflow": "workflow workflows roadmap project projects planning sprint backlog milestone milestones tasks retrospective coordination decision decisions requirements checklist brainstorm brainstorming team teams",
    "Productivity": "calendar inbox reminders files folders organize organisation organization schedule templates slack notion obsidian spreadsheets",
    "Education": "training teaching tutorial tutorials lessons exam exams quiz classroom course courses textbook curriculum homework coaching",
    "Web and design": "browser browsers webpage wordpress layout layouts interface interfaces designer styling navigation component components colors fonts branding",
    "Travel and hospitality": "flights itinerary itineraries lodging airbnb hotel hotels vacation tourism accommodation",
    "Games and recreation": "games game gaming puzzle puzzles chess dungeons tabletop rpg player gameplay",
}
WORDS = {k: set(v.split()) for k, v in LABELS.items()}
BIOLOGY = "Biological interpretation"
STRICT_BIOLOGY = set("""
microbiome microbiota metagenomic metagenomics metatranscriptomics amplicon qiime 16s
transcriptomic transcriptomics proteomic proteomics metabolomic metabolomics epigenomic
epigenomics genomic genomics genome genomes rnaseq scrna gwas crispr fastq vcf genotyping
chromatin phylogenetic phylogenetics phylogeny alphafold pdb bioinformatics rna dna
protein proteins gene genes sequencing taxonomic
""".split())


def category(row, inherited=None):
    existing = row["category"]
    if existing == "Literature and citations":
        return existing
    name, description = (set(re.findall(r"[^\W_]+", row[k].lower())) for k in ("name", "description"))
    tokens = name | description
    strict = tokens & STRICT_BIOLOGY
    if len(strict) >= 2:
        return BIOLOGY
    if inherited and inherited != "Other":
        existing = inherited
    # Broad upstream matches such as "mechanism" and "enrichment" need corroboration.
    if existing == BIOLOGY and not (strict or tokens & WORDS[BIOLOGY]):
        existing = "Other"
    if existing not in ("Other", "Software development"):
        return existing
    for tokens, minimum in ((name, 1), (description, 2)):
        if existing == "Software development":
            if (tokens & {"malware", "ransomware", "phishing", "cybersecurity"}
                    and len(tokens & WORDS["Security and privacy"]) >= minimum):
                return "Security and privacy"
            continue
        counts = {label: len(tokens & words) for label, words in WORDS.items()}
        best = max(counts, key=counts.get)
        if counts[best] >= minimum and list(counts.values()).count(counts[best]) == 1:
            return best
    return existing


def annotate(rows):
    config = yaml.safe_load(Path(__file__).resolve().parents[1].joinpath("discovery.yaml").read_text())
    curated = {entry["repo"].casefold() for entry in config["awesome_lists"]}
    active = {(r["repo"], r["path"]): r for r in rows if r["status"] != "removed"}
    owners = defaultdict(set)
    collections = defaultdict(set)
    for r in active.values():
        collections[r["repo"]].add(r["bundle"])
        if not r.get("fork") and r["status"] not in ("stale", "unread", "pending"):
            owners[r["bundle"]].add(r["repo"].split("/")[0].casefold())
    # A mirror repeating hundreds of other owners' bundles casts a fraction of a vote per copy.
    shared = Counter(o for group in owners.values() if len(group) > 1 for o in group)
    for row in rows:
        row["format_check"] = row["score"]
        row["category"] = category(row)
        original = active.get((row["repo"], original_path(row["path"])))
        row["translation_of"] = original["path"] if original else None
        owner = row["repo"].split("/")[0].casefold()
        lists = curated.intersection(o.casefold() for o in row["origins"])
        others = owners[row["bundle"]] - {owner}
        strength = sum(1 / math.sqrt(max(1, shared[o])) for o in sorted(others))
        upkeep = {100: 8, 60: 4}.get(row["maintenance"], 0)
        adoption = row["adoption"] / 10
        # A star or list entry concerns the whole repository, not each of its skills.
        count = len(collections[row["repo"]])
        weight = math.sqrt(100 / max(100, count))
        row["value"] = round(weight * (12 * min(4, len(lists)) + upkeep + adoption)
                             + 11 * min(3, strength), 2)
        reasons = []
        if lists:
            reasons.append(f"Repository in {len(lists)} curated list" + ("s" if len(lists) != 1 else ""))
        if others:
            reasons.append(f"Exact copy under {len(others)} other owner" + ("s" if len(others) != 1 else ""))
        if upkeep:
            reasons.append("Repository updated within " + ("90 days" if upkeep == 8 else "a year"))
        if adoption:
            reasons.append(f'{row["stars"]:,} repository stars and {row["forks"]:,} forks')
        if weight < 1 and (lists or upkeep or adoption):
            reasons.append(f"Repository evidence shared across {count:,} bundles")
        row["value_reasons"] = " · ".join(reasons) or "No evidence of value recorded"
    bundles = defaultdict(list)
    for r in active.values():
        bundles[r["bundle"]].append(r)
        if r["translation_of"]:
            label = active[r["repo"], r["translation_of"]]["category"]
            if label != "Other":
                r["category"] = category(r, label)

    for group in bundles.values():
        # This display preference does not establish authorship.
        lead = min(group, key=lambda r: (r["score"] is None, r["fork"], bool(r["translation_of"]),
                                         -r["value"], r["id"]))
        for r in group:
            r["representative"] = lead["id"]

    ties = Counter()

    def ordering(row):
        k = row["value"], row["repo"]
        ties[k] += 1
        return row["score"] is None, -row["value"], ties[k], row["id"]

    rows.sort(key=lambda r: r["id"])
    rows.sort(key=ordering)
