# TypeSafe Jev & LangGraph Integration Plan for FinAI

## Executive Summary

This plan outlines the architectural refactoring of FinAI to replace brittle heuristic parsers, multi-format regexes, hardcoded typo lookup dictionaries, and ambiguous prompt-and-parse loops with **TypeSafe's System One model (Jev)** integrated with **LangChain / LangGraph**.

TypeSafe Jev provides fast, typed judgments (`Choice`, `Noul`, `Score`) with calibrated probabilities, allowing deterministic application code to retain full control while delegating semantic interpretation, classification, and disambiguation to System One AI.

---

## Architecture Diagram

```mermaid
flowchart TD
    subgraph Data Ingestion Pipeline
        Upload[Spreadsheet / File Upload] --> SchemaDet[TypeSafe Jev: Header & Column Role Discovery]
        SchemaDet --> ParseRows[Deterministic Chunking & Row Parsing]
        ParseRows --> TotalFilter[TypeSafe Jev: Summary Row Noul Filter]
        TotalFilter --> CatClass[TypeSafe Jev: Category Choice Classifier]
        CatClass --> DB[(PostgreSQL / SQLite Database)]
    end

    subgraph Chat Agent Pipeline
        UserQuery[User Chat Query] --> JevRouter[LangGraph Jev Pre-Router Node]
        JevRouter -- Ambiguous Intent (Noul > 0.65) --> ClarifyMsg[Fast Clarification Response]
        JevRouter -- Clear Deterministic Query --> DirectSQL[Parameterized Read-Only SQL Tool]
        JevRouter -- Complex Analytical Query --> ReActLoop[LangGraph Gemini ReAct Loop]
        DirectSQL & ClarifyMsg & ReActLoop --> Response[Final User Response]
    end
```

---

## 1. Setup & Environment Configuration

### 1.1 Dependency Installation
Add `typesafe-sdk` to `backend/pyproject.toml`:
```bash
cd backend
uv add typesafe-sdk
```

### 1.2 Environment Variables
Ensure `TYPESAFE_API_KEY` is configured in `backend/.env` and Cloud Run deployment secrets alongside `GEMINI_API_KEY`:
```env
TYPESAFE_API_KEY=ts_...
GEMINI_API_KEY=AIza...
DATABASE_URL=sqlite+aiosqlite:///data/expenses.db
```

### 1.3 Async Client Singleton
Create `backend/app/typesafe_client.py`:
```python
import os
from typesafe_sdk import AsyncTypeSafeClient

def get_typesafe_client() -> AsyncTypeSafeClient:
    api_key = os.environ.get("TYPESAFE_API_KEY")
    return AsyncTypeSafeClient(api_key=api_key)
```

---

## 2. Ingestion Pipeline Refactoring

### 2.1 Spreadsheet Column & Schema Discovery
* **Target File**: `backend/app/api/endpoints/expenses.py`
* **Replaces**: `detect_columns` (brittle substring matching and naive index fallback).
* **Implementation**:
  Pass column names and preview sample rows to Jev to classify column roles using parallel `Choice` questions:
  ```python
  from typesafe_sdk import AsyncTypeSafeClient, Choice

  async def detect_spreadsheet_columns(df_preview: dict) -> dict:
      col_choices = {str(i): f"Column '{c}'" for i, c in enumerate(df_preview["columns"])}
      col_choices_with_none = {**col_choices, "none": "Not present in spreadsheet"}

      async with AsyncTypeSafeClient() as client:
          res = await client.system_one(
              state={"preview_rows": df_preview["rows"], "columns": df_preview["columns"]},
              questions={
                  "date_idx": Choice(
                      instructions="Which column contains the transaction date?",
                      criteria=col_choices
                  ),
                  "amount_idx": Choice(
                      instructions="Which column contains the financial expense amount or cost?",
                      criteria=col_choices
                  ),
                  "desc_idx": Choice(
                      instructions="Which column contains the merchant, vendor, or transaction description?",
                      criteria=col_choices
                  ),
                  "cat_idx": Choice(
                      instructions="Which column contains the category or expense type if present?",
                      criteria=col_choices_with_none
                  ),
              }
          )
      return {
          "date": df_preview["columns"][int(res.choices["date_idx"].choice)],
          "amount": df_preview["columns"][int(res.choices["amount_idx"].choice)],
          "description": df_preview["columns"][int(res.choices["desc_idx"].choice)],
          "category": None if res.choices["cat_idx"].choice == "none" else df_preview["columns"][int(res.choices["cat_idx"].choice)]
      }
  ```

### 2.2 Category Classification
* **Target Files**: `backend/app/api/endpoints/expenses.py` and `backend/scripts/clean_and_import.py`
* **Replaces**: `clean_category` (70+ lines of hardcoded typo tuples).
* **Taxonomy Definition**:
  ```python
  EXPENSE_CATEGORIES = {
      "Groceries": "Supermarkets, food stores, fruit & vegetable markets",
      "Gelato/Dining Out": "Restaurants, coffee, cafes, bars, takeaways, gelato, bakery",
      "Rent": "Apartment rent payments",
      "Phone Bill": "Mobile cellular subscriptions, SIM recharges",
      "Apartment Bills": "Electricity, gas, heating, water, condominium charges",
      "Apartment Items": "Furniture, appliances, kitchen tools, household supplies",
      "Clothing & Shoes": "Apparel, footwear, tailoring, fashion accessories",
      "Bicycle/Cycle": "Bicycles, bike parts, maintenance, cycling gear",
      "Grooming": "Haircuts, barbershop, toiletries, personal care",
      "Travel & Transit": "Trains, buses, flights, public transit, hotels, taxis",
      "Entertainment & Leisure": "Cinema, concerts, parties, games, subscriptions",
      "Gifts": "Presents, donations, souvenirs",
      "Medical/Hospital": "Pharmacy, doctor appointments, hospital fees, medication",
      "Fees & Licenses": "Bank fees, government licenses, administrative charges",
      "Apartment Repair": "Plumbing, electrical repairs, maintenance services",
      "General/Others": "Miscellaneous or uncategorized expenses"
  }
  ```
* **Implementation**:
  Batch classify transaction descriptions using Jev `Choice`:
  ```python
  async def classify_expense_category(description: str, raw_category: str | None = None) -> str:
      async with AsyncTypeSafeClient() as client:
          res = await client.system_one(
              state={"description": description, "raw_category": raw_category or ""},
              questions={
                  "category": Choice(
                      instructions="Classify this expense into the single most fitting category.",
                      criteria=EXPENSE_CATEGORIES
                  )
              }
          )
      return res.choices["category"].choice
  ```

### 2.3 Summary and Total Row Filtering
* **Target File**: `backend/app/api/endpoints/expenses.py`
* **Replaces**: `is_total` substring checks on `"total"`.
* **Implementation**:
  Send candidate rows to Jev with parallel `Noul` questions to detect summary/total rows across languages (e.g. `TOTALE`, `Saldo`, `Somma`):
  ```python
  from typesafe_sdk import Noul

  async def filter_summary_rows(candidate_rows: list[dict]) -> list[dict]:
      questions = {
          f"row_{i}": Noul(
              instructions="Is this row a total, subtotal, monthly balance, or summary row rather than an individual line-item transaction?"
          )
          for i in range(len(candidate_rows))
      }
      async with AsyncTypeSafeClient() as client:
          res = await client.system_one(
              state={"rows": candidate_rows},
              questions=questions
          )
      
      # Keep only line-item rows (probability of being a total row < 0.5)
      return [
          row for i, row in enumerate(candidate_rows)
          if res.nouls[f"row_{i}"].noul < 0.5
      ]
  ```

---

## 3. LangChain & LangGraph Jev Integration for Chat Agent

### 3.1 Pre-Router Node with Jev (`Choice` + `Noul`)
* **Target File**: `backend/app/agent/graph.py`
* Integrate Jev directly into the LangGraph state machine to perform zero-shot ambiguity detection and intent routing before hitting heavy LLM loops.

```python
from typesafe_sdk import AsyncTypeSafeClient, Choice, Noul
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from app.agent.state import AgentState

async def jev_router_node(state: AgentState, config: RunnableConfig) -> dict:
    latest_message = state["messages"][-1].content

    async with AsyncTypeSafeClient() as client:
        res = await client.system_one(
            state={"user_message": latest_message},
            questions={
                "is_ambiguous": Noul(
                    instructions="Is this query ambiguous between asking for a single transaction vs a category total?"
                ),
                "intent": Choice(
                    instructions="What is the primary intent of the user's inquiry?",
                    criteria={
                        "category_total": "Questions regarding total spending on a category, season, or time frame",
                        "single_transaction": "Questions regarding highest purchase, specific receipt, or merchant lookup",
                        "complex_analysis": "Complex cross-period comparisons or queries requiring freeform SQL",
                        "general_chat": "Greetings or general questions"
                    }
                ),
                "category": Choice(
                    instructions="Which category is referenced in the query, if any?",
                    criteria={**EXPENSE_CATEGORIES, "none": "No category mentioned"}
                )
            }
        )

    # 1. Early return on ambiguity (calibrated probability check)
    if res.nouls["is_ambiguous"].noul > 0.65:
        return {
            "messages": [
                AIMessage(
                    content="Your question could mean either your single largest transaction or your total category spend. Which one would you like to see?"
                )
            ],
            "next_step": "end"
        }

    # 2. Fast deterministic route
    intent = res.choices["intent"].choice
    target_category = res.choices["category"].choice
    return {
        "router_decision": intent,
        "target_category": None if target_category == "none" else target_category,
        "next_step": "execute_tool" if intent in ["category_total", "single_transaction"] else "react_agent"
    }
```

### 3.2 StateGraph Wiring
```python
from langgraph.graph import StateGraph, END
from app.agent.state import AgentState

def build_agent_graph():
    builder = StateGraph(AgentState)
    builder.add_node("router", jev_router_node)
    builder.add_node("direct_tool", direct_tool_node)
    builder.add_node("react_agent", react_agent_node)

    builder.set_entry_point("router")

    builder.add_conditional_edges(
        "router",
        lambda state: state.get("next_step"),
        {
            "end": END,
            "execute_tool": "direct_tool",
            "react_agent": "react_agent"
        }
    )

    builder.add_edge("direct_tool", END)
    builder.add_edge("react_agent", END)

    return builder.compile()
```

---

## 4. Verification and Testing

1. **Unit Testing**:
   - `backend/tests/test_typesafe_ingestion.py`: Verify column detection with sample Italian bank export headers (`Data`, `Causale`, `Importo`), multilingual category resolution, and total row filtering.
   - `backend/tests/agent/test_jev_router.py`: Test router node for clean separation between transaction queries, category aggregate queries, and ambiguous prompts.
2. **End-to-End Regression Test**:
   ```bash
   cd backend && uv run pytest
   ```
3. **Frontend Compatibility**:
   Ensure API contracts remain consistent so `frontend/src/App.tsx` requires zero breaking changes:
   ```bash
   cd frontend && npm run build
   ```
