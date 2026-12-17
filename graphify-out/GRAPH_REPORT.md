# Graph Report - Yns  (2026-12-17)

## Corpus Check
- Corpus is ~744 words - fits in a single context window. You may not need a graph.

## Summary
- 12 nodes · 12 edges · 2 communities (1 shown, 1 thin omitted)
- Extraction: 75% EXTRACTED · 25% INFERRED · 0% AMBIGUOUS · INFERRED: 3 edges (avg confidence: 0.78)
- Token cost: 74,518 input · 0 output

## Community Hubs (Navigation)
- Graphify Tooling
- Karpathy Coding Guidelines

## God Nodes (most connected - your core abstractions)
1. `Karpathy Guidelines` - 5 edges
2. `graphify usage rules` - 5 edges
3. `graphify-out/ knowledge graph` - 3 edges
4. `graphify skill (/graphify trigger)` - 2 edges
5. `GRAPH_REPORT.md` - 2 edges
6. `Andrej Karpathy` - 1 edges
7. `Think Before Coding` - 1 edges
8. `Simplicity First` - 1 edges
9. `Surgical Changes` - 1 edges
10. `Goal-Driven Execution` - 1 edges

## Surprising Connections (you probably didn't know these)
- `graphify skill (/graphify trigger)` --conceptually_related_to--> `graphify usage rules`  [INFERRED]
  .claude/CLAUDE.md → CLAUDE.md
- `graphify skill (/graphify trigger)` --conceptually_related_to--> `graphify-out/ knowledge graph`  [INFERRED]
  .claude/CLAUDE.md → CLAUDE.md
- `graphify usage rules` --conceptually_related_to--> `Yns project`  [INFERRED]
  CLAUDE.md → README.md

## Hyperedges (group relationships)
- **Karpathy four coding principles** — _claude_skills_karpathy_guidelines_skill_think_before_coding, _claude_skills_karpathy_guidelines_skill_simplicity_first, _claude_skills_karpathy_guidelines_skill_surgical_changes, _claude_skills_karpathy_guidelines_skill_goal_driven_execution [EXTRACTED 1.00]

## Communities (2 total, 1 thin omitted)

### Community 0 - "Graphify Tooling"
Cohesion: 0.47
Nodes (6): graphify skill (/graphify trigger), GRAPH_REPORT.md, graphify-out/ knowledge graph, graphify usage rules, graphify update (AST-only refresh), Yns project

## Knowledge Gaps
- **3 isolated node(s):** `Andrej Karpathy`, `graphify update (AST-only refresh)`, `Yns project`
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 7 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Are the 2 inferred relationships involving `graphify usage rules` (e.g. with `graphify skill (/graphify trigger)` and `Yns project`) actually correct?**
  _`graphify usage rules` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Andrej Karpathy`, `graphify update (AST-only refresh)`, `Yns project` to the rest of the system?**
  _3 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Are the 2 inferred relationships involving `graphify skill (/graphify trigger)` (e.g. with `graphify-out/ knowledge graph` and `graphify usage rules`) actually correct?**
  _`graphify skill (/graphify trigger)` has 2 INFERRED edges - model-reasoned connections that need verification._