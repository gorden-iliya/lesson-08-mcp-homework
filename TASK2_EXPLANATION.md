# Task 2: A write tool, `create_ticket`

## The goal
So far the agent only **reads** tickets. Task 2 lets it **file** one, so "E010 can't connect to the VPN" creates a new row in the `tickets` table.

It's built the same way as task 1 (a function in `db.py` plus a tool in `server.py`). The difference is that this tool **changes data**, so you copy the lab's existing write tool, `create_access_request`, instead of a read tool.

**The boundary:** the tool files the ticket and stops. It doesn't approve, assign or fix anything. Approval gates are Lesson 9's job, so no approval logic goes in.

## Step 1: Look at the data
- **Ticket columns:** `ticket_id`, `employee_id`, `category`, `subcategory`, `priority`, `status`, `subject`, `description`, `created_at`, `assigned_team`, `related_system_id`.
- **The tool gets only 4 values from the caller** (`employee_id`, `subject`, `description`, `category`). The other columns need defaults.
- **Existing tickets:** ids `T001`–`T006`. Categories are Access, Hardware, Security and Onboarding. **Every ticket's team is `IT`**; the only other team name in the data is `HR`.

## Step 2: Write `create_ticket(...)` in `db.py`, following `create_access_request`
1. **Check the employee exists.** An unknown id is an error and nothing is inserted (the same check as in task 1).
2. **Generate the next id**, e.g. `TCK-0001`. Look up the highest existing `TCK-` id and add 1. Only look at `TCK-` ids: the seed's `T001` would break the number parsing.
3. **Fill the defaults:**

   | Column | Value |
   |---|---|
   | `status` | `'open'` |
   | `assigned_team` | from the category (step 3) |
   | `subcategory` | same as category (there's no input for it) |
   | `priority` | `'medium'` |
   | `created_at` | current time in UTC, the same format as `create_access_request` |
   | `related_system_id` | `NULL` |

4. **Insert the row,** call `conn.commit()`, and **return the new record** as a dict so the agent can tell the user the ticket id.

## Step 3: Choose the team from the category
A small dictionary, for example:
```
access → IT    hardware → IT    software → IT    network → IT
security → Security    onboarding → IT    hr → HR
```
Matching ignores case. A category not in the dictionary needs a fallback (see decision 2 below).

## Step 4: Expose it as a tool in `server.py`
This docstring matters even more than in task 1, because a wrong call **writes data**:
- **When to use it:** only when the user reports a problem or explicitly asks for a ticket.
- **When not to:** questions about software *access or licenses* go to `create_access_request`, not a ticket. The eval case "I'm E010 and Webex says I'm not licensed" expects `create_access_request`, so filing a ticket there would lower the Necessity score.
- **Look up the person first** with `get_employee` if you only have a name.
- **It returns the new ticket** with status `open`; it doesn't fix the problem.

## Step 5: Test without the agent
| Call | Expected |
|---|---|
| `create_ticket("E010", "VPN not connecting", "...", "Network")` | `TCK-0001`, status `open`, team `IT` |
| The same call again | `TCK-0002` (the id counts up) |
| `list_employee_tickets("E010")` | now shows T001 and the new tickets (task 1 sees task 2's writes) |
| `create_ticket("E999", ...)` | error, nothing inserted |
| Category `"Security"` | team `Security` |

The database lives in memory, so new tickets disappear when the server restarts. That's by design in the lab.

## Step 6: Test end to end
Start the server, then run `python agent.py "E010 can't connect to the VPN"`. It should call `create_ticket` and reply with the new ticket id. Confirm `agent.py` is still unchanged.

## Step 7: Re-run the eval
Run `python eval/eval.py`. Tool choice should still be 0.83 and Necessity 1.00. The main risk is the Webex case calling `create_ticket`.

## Step 8: Commit
Commit `server/db.py` and `server/server.py`.

---

## Two decisions before writing the code
1. **Ticket id format:** `TCK-0001` as the README says (recommended), or continue the seed's `T007`?
2. **Unknown category:** send it to the IT team (recommended), or return an error?
