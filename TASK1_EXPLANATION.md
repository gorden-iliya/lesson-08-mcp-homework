# Task 1: Operational lookup tools, step by step

## The goal
The NovaOps agent can already look up employees and software seats. Task 1 lets it answer two more kinds of questions:
- **Hardware:** "Any spare laptops in the US?"
- **Tickets:** "What tickets does E010 have open?"

The lesson: **you only change the server.** The agent (`agent.py`) asks the server for its tool list every time it connects, so new tools show up on their own.

## How a tool is built in this project
Every database tool has two layers:

```
agent.py  ──MCP──►  server/server.py   ──►   server/db.py   ──►  SQLite (seed data)
(unchanged)         the tool: name +         the SQL query
                    description + args
```

- **`db.py`** is a plain Python function that runs SQL and returns rows. It knows nothing about MCP.
- **`server.py`** is a small wrapper marked `@mcp.tool()`. The function name becomes the tool name, the docstring becomes the description the model reads, and the arguments become the input schema.

The homework says to copy the existing `check_software_subscription`, which follows exactly this pattern.

## Step 1: Look at the data
Check what values the tables actually hold before writing any SQL:
- **`assets`:** types are `Laptop` and `Monitor`. Statuses are `assigned`, `registered` and `available`. Locations are full country names: Israel, Germany, United Kingdom, India.
- **Only two items are available:** laptop A005 and monitor A006, both in Israel. **There are no US assets**, so "spare laptops in the US?" should honestly answer "none".
- **`tickets`:** E010 has one ticket, T001 (Webex license, status `open`). Other statuses include `pending_approval`, `planned` and `waiting_on_manager`.

## Step 2: Write `check_asset_inventory(asset_type, location)` in `db.py`
- SQL: select from `assets` where `status = 'available'` and the type and location match.
- **Matching choices:**
  - Ignore case, and accept the plural, so `laptops` finds `Laptop`.
  - Translate abbreviations to country names (`US` → `United States`, `UK` → `United Kingdom`), because people type the short form while the data stores the full name.
- **No match returns an empty list,** not an error. "Nothing spare" is a valid answer.

## Step 3: Write `list_employee_tickets(employee_id)` in `db.py`
- First check the employee exists. An unknown id like `E999` returns an error such as "No employee 'E999', look them up with get_employee first", the same as the existing `create_access_request`. That stops the agent from saying "no tickets" about someone who doesn't exist.
- Then return **all** of that employee's tickets, with status, newest first. The README fixes the signature with no status argument, so the model filters for "open" when it writes the answer.

## Step 4: Expose both as tools in `server.py`
- Add two `@mcp.tool()` functions that just call the `db.py` functions.
- **The docstrings matter most here.** They're the only thing the model reads when choosing a tool, so they say *when* to use the tool ("use this for equipment-availability questions…"), not just what it does.
- Update the module comments that list the tools.

## Step 5: Test without the agent
Call the `db.py` functions directly in Python. This needs no server and no AWS:

| Call | Expected |
|---|---|
| `check_asset_inventory("Laptop", "US")` | `[]` |
| `check_asset_inventory("laptops", "Israel")` | `[A005]` |
| `check_asset_inventory("monitor", "IL")` | `[A006]` |
| `check_asset_inventory("Laptop", "UK")` | `[]` (A003 is assigned, not spare) |
| `list_employee_tickets("E010")` | `[T001, open]` |
| `list_employee_tickets("E999")` | error |

## Step 6: Test end to end with the real agent
1. Start the server: `cd server && python server.py`. It builds the KB index through Bedrock at startup.
2. In a second terminal, ask:
   - `python agent.py "Any spare laptops in the US?"` → should call `check_asset_inventory`
   - `python agent.py "What tickets does E010 have open?"` → should call `list_employee_tickets`
3. Check the "Connected. Tools: …" line now lists 8 tools.
4. Confirm `git diff` shows no changes to `agent.py`.

## Step 7: Check nothing else broke
Run `python eval/eval.py` over the 12 existing cases. The scores should match the starting point: tool choice 0.83, everything else 1.00. The main thing to watch is **Necessity**, which drops if the new tools tempt the model into calls a case didn't need.

## Step 8: Commit
Commit only `server/db.py` and `server/server.py`, which also proves `agent.py` wasn't touched.
