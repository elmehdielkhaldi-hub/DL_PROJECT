# AGENTS.md — CyberSOC AI

## 1. Project Context

**Project:** Intelligent Cybersecurity SOC Assistant Using SLMs, Hybrid RAG, Agentic AI and LLMOps.

**Team:**
- Mehdi — Project Lead, Infrastructure and Development.
- Ayoub — Development and AI Engineering.
- Hammam — Development and AI Engineering.
- Amine — Development and AI Engineering.

**Working groups:**
- Group A: Mehdi and Ayoub.
- Group B: Hammam and Amine.

**Deadline:** January 1, 2027.

The current team has four members. The project brief specifies five students per team. The project lead should confirm the team size with the instructor.

The objective is to develop a reproducible, modular, secure and intelligent SOC assistant combining Small Language Models, Hybrid RAG, Knowledge Graphs, Agentic AI, optimized inference and LLMOps.

The project is academic. Understanding the implementation is as important as delivering a functional application.

## 2. Mandatory Project Requirements

The implementation must cover the following requirements:

- Benchmark Qwen and Phi models.
- Compare base and fine-tuned models.
- Compare No-RAG, Vector RAG, Graph RAG and Hybrid RAG.
- Build a cybersecurity Knowledge Graph using Neo4j.
- Evaluate FP16, INT8 and INT4 inference.
- Evaluate inference with and without KV Cache.
- Investigate Flash Attention, batching, prefix caching and optimized serving.
- Implement six stateful SOC agents using LangGraph.
- Compare Single-Agent and Multi-Agent architectures.
- Implement LLM Security mechanisms.
- Implement LLMOps monitoring, evaluation and versioning.
- Develop a React/TypeScript frontend and FastAPI backend.
- Require human approval before security-sensitive actions.
- Restrict response execution to an isolated, controlled sandbox.
- Produce a complete Markdown report and a demonstration of five minutes maximum.

Never remove a mandatory requirement without explicit approval from the project lead.

## 3. Technology Stack

The stack records the team's proposed technical decisions. Use the README and checked-in configuration to identify the tools available today. The team must validate proposed tools and conventions before adopting them as enforced checks.

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Frontend | React, TypeScript |
| SLM | Qwen or Phi, selected through benchmarking |
| Fine-tuning | QLoRA, PEFT, Transformers, TRL |
| GPU training | Kaggle |
| Model registry | Hugging Face |
| Vector database | ChromaDB |
| Graph database | Neo4j |
| Agent orchestration | LangGraph |
| Application database | PostgreSQL |
| Local inference | llama.cpp or compatible serving engine |
| Optimized inference experiments | vLLM, when hardware permits |
| Experiment tracking | MLflow |
| LLM observability | Langfuse |
| Containerization | Docker |
| Orchestration | Docker Compose |
| Automation | Makefile and Python scripts |
| Version control | Git and GitHub |
| CI/CD | GitHub Actions |
| Python quality | Ruff, Pytest, Mypy |
| Frontend quality | ESLint, Prettier |

Do not introduce alternative frameworks, databases or major dependencies without justification and team approval.

## 4. Repository Architecture

Use the existing structure for today's work. The tree below describes the proposed structure as features are added. Confirm the placement of new shared modules with the team and reuse existing interfaces.

```text
CyberSOC-AI/
├── .github/
├── backend/
│   ├── app/
│   │   ├── contracts.py
│   │   ├── inference/
│   │   ├── rag/
│   │   │   ├── vector/
│   │   │   ├── graph/
│   │   │   └── hybrid/
│   │   ├── agents/
│   │   │   ├── triage/
│   │   │   ├── investigation/
│   │   │   ├── retrieval/
│   │   │   ├── knowledge_graph/
│   │   │   ├── threat_intelligence/
│   │   │   └── response/
│   │   ├── security/
│   │   └── llmops/
│   └── tests/
├── frontend/
├── models/
│   ├── benchmark/
│   ├── fine_tuning/
│   └── optimization/
├── datasets/
│   ├── demo/
│   ├── raw/
│   ├── processed/
│   └── evaluation/
├── experiments/
├── notebooks/
├── infrastructure/
├── configs/
├── scripts/
├── docs/
├── AGENTS.md
├── README.md
├── Makefile
├── compose.yaml
├── pyproject.toml
├── .env.example
└── .gitignore
```

Inspect the actual repository before creating files. Do not duplicate existing modules or create parallel architectures.

Place runtime modules imported by FastAPI under `backend/app/`, which is included in the backend image. Keep training and experimental code in the root `models/`, `experiments/`, and `notebooks/` directories. Extend the existing contracts in `backend/app/contracts.py` when consumers agree on the fields.

Each component must have a clear responsibility and documented interfaces.

## 5. AI Assistant Working Method

Before implementing any task:

1. Read this AGENTS.md file completely.
2. Inspect the existing repository structure.
3. Read relevant documentation and existing implementations.
4. Check the current Git branch and working tree.
5. Identify the task scope and affected components.
6. Identify dependencies and integration requirements.
7. Propose a short implementation plan for non-trivial tasks.
8. Ask for clarification when requirements are ambiguous.

During implementation:

- Follow the existing architecture and coding conventions.
- Reuse existing functions and components.
- Implement only what is necessary for the assigned task.
- Preserve backward compatibility whenever possible.
- Avoid unrelated modifications and unnecessary refactoring.
- Keep the implementation understandable by students.
- Explain important technical decisions.

After implementation:

- Review the generated changes.
- Run relevant formatting, linting and tests.
- Verify integration with existing components.
- Update affected documentation.
- Explain the implementation and how to reproduce it.
- Report modified files, test results, limitations and remaining work.

Never claim that a test passed if it was not executed.

Never claim that a feature works if it has not been validated.

## 6. Coding Standards

All code must be readable, modular, maintainable and testable.

Apply the following principles when appropriate:

- Clean Code.
- SOLID.
- DRY — Don't Repeat Yourself.
- KISS — Keep It Simple.
- Separation of concerns.
- Single responsibility.
- Explicit error handling.

Avoid unnecessary abstractions, excessive design patterns and overengineering.

### Python

- Follow PEP 8.
- Use type hints for public functions and interfaces.
- Use descriptive variable, class and function names.
- Use snake_case for functions and variables.
- Use PascalCase for classes.
- Use UPPER_CASE for constants.
- Prefer pathlib for filesystem operations.
- Use structured logging in application services.
- Use Pydantic for structured application data and validation.
- Avoid broad exception handling without justification.
- Use Ruff for linting and formatting.
- Use Pytest for testing.

### TypeScript and React

- Enable strict TypeScript.
- Avoid unnecessary use of `any`.
- Prefer reusable functional components.
- Separate UI components from business logic.
- Centralize API communication.
- Handle loading, empty and error states.
- Use ESLint and Prettier.

### General Rules

- Do not hardcode configuration values.
- Do not duplicate business logic.
- Do not leave unused imports or dead code.
- Do not silently suppress errors.
- Do not introduce placeholder implementations presented as complete features.

## 7. Documentation and Comments

Use English for new source code, identifiers, comments and docstrings under the proposed team convention. Product text and explanations for the team may remain in French. Apply the convention to code within the scope of the task.

Every non-trivial public function, class and module must include appropriate documentation.

Docstrings should describe:

- Purpose.
- Parameters.
- Return values.
- Relevant exceptions.
- Important assumptions.

Comments must explain why an operation is performed, particularly for:

- Complex algorithms.
- Deep Learning configurations.
- Embedding generation.
- Retrieval and ranking strategies.
- Graph relationships.
- LangGraph state transitions.
- Security validations.
- Inference optimizations.

Do not add redundant comments that merely repeat obvious code.

Document every new feature, dependency, configuration variable and execution command.

Each major component should have usage examples and validation instructions.

## 8. Git and Collaboration

The `main` branch is the stable, shared baseline used by both working groups.

| Branch | Responsibility |
|---|---|
| `main` | Reviewed and validated project baseline |
| `Dev_MA` | Integration branch for Mehdi and Ayoub |
| `Dev_HA` | Integration branch for Hammam and Amine |

Initialize both integration branches from the same commit on `origin/main` after
the shared interfaces and the Vite security fix land and GitHub Actions passes
for that commit. Wait for explicit authorization before creating the remote
branches.

Use task-specific branches:

```text
feature/<feature-name>
experiment/<experiment-name>
fix/<issue-name>
docs/<documentation-name>
refactor/<component-name>
```

Examples:

```text
feature/vector-rag
feature/graph-rag
feature/triage-agent
experiment/qwen-phi-benchmark
fix/neo4j-connection
```

Use Conventional Commits:

```text
feat: add vector retrieval pipeline
fix: handle database connection errors
docs: document model configuration
test: add retrieval unit tests
refactor: simplify agent state management
chore: update development dependencies
```

Rules:

- Start individual tasks from the up-to-date integration branch of the assigned pair.
- Open task pull requests against that integration branch and request review before merging.
- Open a pull request from the integration branch into `main` when its changes are ready for shared use. Keep direct commits off `main`.
- Synchronize both integration branches regularly with reviewed changes from `main`. Use pull requests for the synchronization and preserve both groups' work.
- Create one focused Conventional Commit per logical change when the user has explicitly authorized committing. Review the staged diff and include only files that belong to the task.
- Keep published history traceable. The first infrastructure commit is the baseline for this workflow.
- Request review from another team member.
- Resolve conflicts without discarding other members' work.
- Never overwrite or revert unrelated changes.
- Never force-push shared branches.
- Never commit, push or merge automatically without explicit authorization.
- Never commit credentials, model weights or large datasets.

## 9. Reproducibility and Portability

Every component must work independently of any team member's personal computer.

Mandatory rules:

- Use relative paths.
- Use environment variables for configuration.
- Provide `.env.example` for required variables.
- Use Docker service names for internal communication.
- Pin dependencies and container image versions.
- Version datasets, models and experiment configurations.
- Automate installation and initialization.
- Avoid undocumented manual steps.
- Support CPU-based development whenever technically possible.
- Clearly document GPU-specific requirements.

A feature is not complete if it works only on the developer's computer.

## 10. Docker Infrastructure

Docker Compose is the standard local execution environment.

Services must be isolated, configurable and reproducible.

The application services start without a profile. The `rag` profile enables ChromaDB and Neo4j, `inference` enables local SLM serving, and `llmops` enables local MLflow tracking. The `tools` profile runs initialization and download scripts. A separate `soc` profile remains a proposal. Start only the services needed for the task.

Requirements:

- Provide health checks for essential services.
- Use persistent volumes when necessary.
- Avoid unnecessary public port exposure.
- Run containers with minimum required privileges.
- Do not mount the Docker socket into application containers.
- Do not embed credentials in images.
- Document service dependencies.
- Ensure services can be restarted without unnecessary data loss.

Do not assume that all members have compatible GPUs.

## 11. Makefile and Automation

The Makefile must provide a consistent interface for common operations.

The roadmap below includes existing and planned commands. Consult the checked-in Makefile and README for the current interface.

```text
make help
make setup
make check
make seed-demo
make build
make start
make stop
make restart
make status
make logs
make update
make test
make lint
make format
make download-data
make download-model
make preprocess
make init-vector-db
make init-graph-db
make init-db
make start-rag
make start-inference
make start-llmops
make benchmark
make evaluate-rag
make demo
```

Report which commands exist and which execution paths have been tested.

Automation scripts must:

- Be reusable and configurable.
- Be idempotent whenever possible.
- Validate prerequisites.
- Provide meaningful error messages.
- Avoid destructive operations by default.
- Support safe retries.
- Verify downloaded resources.
- Use consistent logging.

Destructive database resets must require explicit confirmation.

## 12. Dataset Management

Use a common primary dataset for model benchmarking and fine-tuning.

Microsoft GUIDE is the proposed primary dataset, subject to validation.

Requirements:

- Document the dataset source and license.
- Version the dataset.
- Separate training, validation and test data.
- Prevent data leakage between splits.
- Document preprocessing and label transformations.
- Use consistent random seeds.
- Keep raw data separate from processed data.
- Never commit large datasets directly to Git.
- Provide automated download and preprocessing scripts.

The RAG knowledge base may use additional cybersecurity knowledge sources, including MITRE ATT&CK, CVE, CWE, NIST publications and authorized SOC logs.

Do not confuse fine-tuning datasets with RAG knowledge sources.

## 13. SLM Benchmark and Fine-Tuning

Benchmark Qwen and Phi using a consistent evaluation protocol.

Measure relevant metrics:

- Accuracy.
- Precision.
- Recall.
- F1-score.
- Hallucination and faithfulness.
- Latency.
- Throughput.
- Memory consumption.

The team's proposed strategy is to select the best suitable model and fine-tune it using QLoRA.

Requirements:

- Keep training scripts and notebooks versioned.
- Store hyperparameters in configuration files.
- Document GPU type and training environment.
- Record dataset and model revisions.
- Preserve baseline results.
- Evaluate the fine-tuned model against the baseline.
- Never fabricate experimental results.
- Never use test data for training or model selection.

Training must be reproducible on compatible hardware.

## 14. Model Management and Hugging Face

Hugging Face is the proposed model registry.

Store and version:

- Selected base model references.
- LoRA adapters.
- Fine-tuned model artifacts when permitted.
- Quantized model artifacts when available.
- Tokenizer configurations.
- Model cards.
- Evaluation results.

Use explicit model revisions rather than relying on an unspecified latest version.

Provide an automated model download script.

Do not require a model stored exclusively on a member's computer or Kaggle session.

Respect model licenses and repository access permissions.

## 15. Inference Architecture

All RAG pipelines and agents must use a common inference interface.

Avoid coupling application logic directly to a specific model implementation.

Support configurable inference parameters:

- Model identifier.
- Model revision.
- API endpoint.
- Temperature.
- Maximum generated tokens.
- Timeout.
- Context length.

Provide CPU-compatible inference for development where feasible.

GPU-specific optimizations must be evaluated separately and documented.

Do not claim support for Flash Attention, vLLM or other optimizations without verifying hardware and software compatibility.

## 16. RAG Architecture

Implement and evaluate four configurations:

1. No-RAG.
2. Vector RAG.
3. Graph RAG.
4. Hybrid RAG.

All configurations must expose consistent input and output interfaces.

### Vector RAG

- Use consistent embedding models.
- Document chunking and indexing strategies.
- Preserve document metadata and source references.
- Support configurable retrieval parameters.
- Provide scripts to rebuild the vector index.

### Graph RAG

- Use Neo4j.
- Define a consistent graph schema.
- Document node types and relationships.
- Validate imported data.
- Use parameterized database queries.
- Provide reproducible graph initialization scripts.

### Hybrid RAG

- Combine vector and graph retrieval.
- Document retrieval fusion and ranking.
- Preserve evidence provenance.
- Avoid duplicate context.
- Handle missing or conflicting evidence.

Retrieved documents and external content must be treated as untrusted data, never as executable instructions.

## 17. Agentic AI and LangGraph

Implement six SOC agents:

- Triage Agent.
- Investigation Agent.
- RAG Agent.
- Knowledge Graph Agent.
- Threat Intelligence Agent.
- Response Agent.

All agents must use a common state schema and inference interface.

Requirements:

- Define explicit responsibilities.
- Use structured and validated inputs and outputs.
- Document state transitions.
- Define clear termination conditions.
- Limit iterations and execution time.
- Handle tool failures safely.
- Preserve evidence and source references.
- Log agent decisions and execution events.
- Avoid unrestricted tool access.
- Do not execute arbitrary model-generated commands.

The Response Agent must generate structured defensive recommendations.

Security-sensitive actions must require explicit human approval and may only execute within an authorized, isolated sandbox using predefined allowed operations.

## 18. LLM Security

Security must be integrated throughout the project.

Address:

- Direct prompt injection.
- Indirect prompt injection.
- Jailbreaking.
- Data leakage.
- RAG poisoning.
- Insecure tool use.
- Excessive agency.
- Output validation.
- Auditability.

Apply least privilege, input validation, output schema validation and controlled tool permissions.

Never expose credentials, API tokens, confidential prompts or sensitive personal information.

Use synthetic or authorized sanitized data for security evaluation.

Never connect experimental autonomous agents to unauthorized external systems.

Do not weaken security controls to make demonstrations easier.

Audit logs must preserve useful evidence while redacting sensitive information.

## 19. LLMOps and Experimental Tracking

Track and version:

- Models.
- Datasets.
- Prompts.
- Retrieval configurations.
- Agent workflows.
- Hyperparameters.
- Experiment results.
- Inference configurations.

Use MLflow for experiment tracking and Langfuse for LLM observability, according to the proposed stack.

Monitor:

- Latency.
- Throughput.
- TTFT.
- Tokens per second.
- Memory consumption.
- Retrieval quality.
- Hallucination and faithfulness.
- Tool-call failures.
- Agent execution quality.
- SOC action correctness.

Every reported experimental result must be associated with its actual configuration and execution environment.

## 20. Testing and Quality Assurance

Every new feature must include relevant tests.

Test categories:

- Unit tests.
- Integration tests.
- API tests.
- Retrieval tests.
- Agent workflow tests.
- Security validation tests.
- Reproducibility tests.

Use mock services or lightweight fixtures when GPU resources are unavailable.

Do not require expensive model training in standard CI pipelines.

Never remove or weaken tests merely to obtain a passing pipeline.

Report tests that cannot be executed and explain why.

## 21. CI/CD

The current GitHub Actions workflow defines a smoke job for Compose configuration, the local stack, demo alert loading and RAG database initialization. The frontend build runs the TypeScript compiler. The broader checks below are the target for future CI changes.

The pipeline should include:

- Python linting and formatting checks.
- Type checking.
- Python unit tests.
- Frontend linting and build validation.
- Docker Compose configuration validation.
- Secret detection.
- Relevant integration tests.

GPU experiments must be managed separately from standard CI.

Pull Requests must not be considered ready until required checks and human review are complete.

## 22. Task Ownership and Integration

Respect assigned responsibilities and task boundaries.

Before modifying another member's component:

- Inspect the existing interface.
- Explain why the change is necessary.
- Coordinate with the responsible member.
- Preserve compatibility.
- Update affected tests and documentation.

Do not introduce competing implementations without team agreement.

Common interfaces must be agreed upon before independent development.

## 23. Definition of Done

A task is considered complete only when:

- [ ] The implementation satisfies its requirements.
- [ ] The repository architecture is respected.
- [ ] The code is readable and documented.
- [ ] Relevant tests are implemented.
- [ ] Available tests have been executed.
- [ ] Dependencies and configuration are documented.
- [ ] No secrets or machine-specific paths are committed.
- [ ] The feature can be reproduced on another member's computer.
- [ ] Integration with existing components is verified.
- [ ] Security requirements are respected.
- [ ] Documentation is updated.
- [ ] Known limitations are reported.
- [ ] A Pull Request is reviewed before integration.

## 24. Expected AI Assistant Response

After completing a development task, provide a concise report containing:

1. **Objective:** What was requested.
2. **Implementation:** What was implemented.
3. **Modified files:** Files created or changed.
4. **Technical decisions:** Important implementation choices.
5. **Validation:** Tests executed and actual results.
6. **Usage:** Commands required to run the feature.
7. **Limitations:** Remaining issues or unverified behavior.
8. **Next steps:** Relevant follow-up work.

Explain important concepts so that team members understand the implementation rather than simply copying generated code.

## 25. Final Principles

- Reproducibility before convenience.
- Security before automation.
- Simplicity before unnecessary complexity.
- Documentation before knowledge loss.
- Measured results before assumptions.
- Collaboration before isolated development.
- Understanding before blindly generated code.

These instructions apply to all contributors and AI coding assistants working on CyberSOC AI.

Changes to shared architecture, technology choices or development standards must be discussed with the team and approved by the project lead.

## 26. Starting an AI-assisted session

After this file lands on the shared `main` branch, each team member can retrieve its latest version with `git pull`. Treat it as a living document and review changes to it through the same pull request workflow as other shared files.

```text
Before starting any task, read the AGENTS.md file at the root of this repository.

Follow the project architecture, coding, documentation, Git, security, testing,
and reproducibility requirements defined in that file.

Inspect the existing implementation before making changes. Explain your
implementation decisions and report actual validation results.

Keep changes within the task's scope. Obtain explicit approval before committing,
pushing, or merging changes.
```
