# Stage 02 — Task and Task Family Generation

**Project:** Agent World Studio | **Prerequisite:** Validated world from the Stage 01 first-provider milestone | **Output:** Validated task plans and verifier intents, bound to an immutable world revision

## 1. Objective and scope

Generate meaningful, diverse agentic tasks using the actual business capabilities of a previously generated world. This stage specifies what the agent must accomplish and what initial conditions must be present, but does not create task-specific records or execute a reward. The output is a task plan, not yet a runnable evaluation episode.

The generator also accepts a manually authored compatible world bundle. Plan the records and relationships the task needs. Stage 03 creates them, while the referenced world revision stays immutable.

## 2. Input and output contracts

Inputs:

- Stage 01 world with runtime status `passed` and `reviewed_permissions_revision` matching its `world_revision`. It supplies company policies, entity schemas in `domain_model.json`, provider seed contracts in `services.json`, and the reviewed tool catalog in `tools.json`.
- Optional task-generation configuration: number of families and plans, targeted workflows/capabilities, generation model override and deterministic seed.
- Verified business and provider capabilities for seeding, inspection, and execution. The pinned catalog identifies the tools available to the agent.

Give the generator only the schema fragments, capability summaries, and company context relevant to the task. Reserve seeding, reset, raw state inspection, and grading for trusted code.

Output (separate task-plan bundle):

```text
outputs/task-plans/atlas_logistics-v1/
  manifest.json
  families.jsonl
  plans.jsonl
  validation_report.json
```

`manifest.json` contains kind `task_plans`, format version, referenced world ID and content hash, model/prompt versions, generation config (sanitized), file hashes, and validation status. The output must not edit Stage 01 artifacts.

### 2.1 TaskFamilySpec

A family is a reusable description of a class of agentic problems, not a single instruction or a Python program.

```json
{
  "id": "billing_dispute_followup",
  "description": "Find the disputed order, check the approval evidence, and send a policy-compliant response.",
  "business_process_id": "invoice_processing",
  "required_services": ["company_email", "company_chat"],
  "required_entities": ["customers", "orders"],
  "required_capabilities": ["get order", "read relevant email", "read relevant discussion", "send email"],
  "reasoning_dimensions": ["cross_service_retrieval", "conditional_reasoning"],
  "parameter_definitions": [
    {"name": "dispute_count", "type": "integer", "min": 1, "max": 3},
    {"name": "approval_status", "type": "category", "values": ["approved", "pending"]}
  ],
  "state_requirement_templates": ["unresolved_dispute", "approval_evidence"],
  "outcome_intents": ["appropriate_customer_response", "preserve_unrelated_messages"]
}
```

Bind capability descriptions to tool IDs and check the relevant input and output schemas. If a provider omits an output schema, use verified tool behavior to confirm the needed fields. Check that the world can represent the records and relationships, the adapter can seed the app evidence, and the verifier can inspect the intended outcome. Vary the structure of task branches as well as names and values.

### 2.2 TaskPlan

A plan instantiates a family at the semantic level. Use symbolic roles for records and evidence to be created in Stage 03.

```json
{
  "id": "billing_dispute_001",
  "family_id": "billing_dispute_followup",
  "instruction_template": "Review the billing dispute from {{ customer_name }} for order {{ order_id }} and respond according to the available approval evidence.",
  "bindings_required": ["customer_name", "order_id"],
  "policy_ids": ["refund_approval"],
  "target_capabilities": ["cross_service_retrieval", "policy_reasoning"],
  "difficulty_target": "medium",
  "initial_conditions": [
    {"type": "record_present", "entity": "customers", "role": "customer"},
    {"type": "record_present", "entity": "orders", "role": "order", "references": {"customer_id": "customer"}},
    {"type": "evidence_present", "service_id": "company_chat", "role": "approval", "order_role": "order", "status": "pending"}
  ],
  "required_tool_ids": ["orders.get", "company_email.search", "<discovered chat-read tool>", "<discovered email-send tool>"],
  "outcome_intents": [
    {"type": "response_sent", "recipient_role": "customer", "constraint": "Send an update without promising a refund while approval is pending."},
    {"type": "unchanged", "scope": "unrelated_records"}
  ],
  "status": "planned"
}
```

Placeholder tool IDs above must be replaced by concrete IDs in real artifacts. Use validated requirement types and typed payloads. Start with the minimal vocabulary justified by two or three concrete workflows; reject unknown types instead of treating them as supported. Semantic intents that cannot yet be evaluated deterministically must be marked unverified and cannot qualify for Stage 03 scoring until an explicit evaluator exists.

When a plan depends on company policy, list its IDs in `policy_ids`. Resolve every ID against `company.json` in the referenced world revision. Reject plans that require a missing policy. For a scored policy requirement, plan how the agent will get the rule through its instructions or available tools.

Stage 03 binds the symbolic roles to concrete records before rendering the final instruction. A target difficulty describes the intended challenge.

## 3. Generation workflow

```text
Validated world → Capability summary → Discover task families
 → Sample/plan concrete tasks → Validate tool and state feasibility
 → Validate outcome intents and deduplicate → Persist task-plan bundle
```

Use the shared renderer and structured-output LLM client with bounded repair. Both operations use `generation/tasks/prompts/system.md`. Family generation renders `families.jinja2`, and plan generation renders `plans.jinja2` from the same directory.

The LLM proposes families, objectives, constraints, required evidence, and outcome intents. Deterministic code checks entity and field references, tool availability, accepted arguments, exposed result fields, supported requirement types, and obvious duplication. Reject and report a plan if the pinned tools cannot perform a required action or retrieve a needed fact. Stage 03 must still prove that the actual tool sequence works.

Define and record an interpretable task signature using the family, relevant tools, goal structure and conditions. Report exact duplicates and flag semantic near-duplicates for review. Different parameters in the same family are legitimate, but changing names alone is not new structural coverage. Do not force equal distributions if the selected world cannot support a requested capability.

## 4. Interface and ownership

The proposed task generator reads model settings from the `generation` section of the world YAML.

```python
plans_path = generate_tasks(
    world_path="outputs/worlds/atlas_logistics",
    config="configs/examples/logistics.yaml",
    output_dir="outputs/task-plans/atlas_logistics-v1",
)
```

```bash
uv run agws generate-tasks --world outputs/worlds/atlas_logistics \
  --config configs/examples/logistics.yaml --output outputs/task-plans/atlas_logistics-v1
uv run agws validate-tasks --world outputs/worlds/atlas_logistics \
  --plans outputs/task-plans/atlas_logistics-v1
```

`generation/tasks/` owns family and plan generation. Common contracts own serialized types. Validation uses the world domain model, approved tool catalog, and provider capability metadata. Tool behavior remains in the Stage 01 runtime.

## 5. Implementation checkpoints

| Checkpoint | Deliverable | Independently checkable result |
|---|---|---|
| T0 | Two or three manually authored family/plan fixtures, schema models | Valid plans load. Invalid tool IDs, missing families or policies, unknown condition types and broken world references fail clearly. |
| T1 | World capability summary and feasibility checks | Plans requiring absent tools, unavailable fields, or unsupported seed requirements fail with a named capability gap. |
| T2 | Structured LLM family generator and plan generator | Mocked response tests; persisted artifacts from a live run on one validated world. |
| T3 | Coverage, deduplication and reporting | Family counts, capability coverage and duplication evidence; inspect representative plans manually. |
| T4 | SDK/CLI and saved-output reload | Plans reload with generation endpoint disabled; input world hashes unchanged. |

## 6. Exit gate

- Produce at least five distinct families and at least two plans per family on a suitable world, or explicitly report capability limitations and adjust the target with approval. Include a task with an observable state change and a task with a conditional branch. Where tool coverage allows, include a task that uses both business and provider tools.
- Every accepted plan references a real world revision, available tools and supported state requirement types; unsupported plans are rejected, not silently discarded.
- Separate agent instruction templates from private outcome intents and future binding data. No hidden answer or privileged operation is intentionally placed in the prompt.
- Produce a validation report and representative manual review demonstrating structural variation, not merely parameter changes. Report the number of attempted, accepted and rejected plans and why.
- Provide runnable tests and documented commands. Record which claims are static checks only: **solvability and verifier soundness are not certified at Stage 02**.

## 7. Non-goals and handoff

Stage 03 consumes the validated world and plans, generates concrete business rows and native app seed payloads, binds the symbolic roles, renders the task, and compiles testable verifier conditions.
