"""
NovaOps MCP server — policies + knowledge base + database (Exercise 3).

Exercise 1's server exposed two filesystem tools. This one keeps those and adds
four more, each backed by a completely different system:
  - search_knowledge_base()       -> vector search over the IT KB (rag.py)
  - get_employee()                -> a SQL lookup in the NovaOps database (db.py)
  - check_software_subscription() -> a SQL read: SaaS seat usage (db.py)
  - create_access_request()       -> a SQL WRITE: file an access request (db.py)
  - check_asset_inventory()       -> a SQL read: spare hardware by type + location
  - list_employee_tickets()       -> a SQL read: an employee's IT tickets
  - create_ticket()               -> a SQL WRITE: file an IT support ticket (db.py)

Six tools, three backends (plain files, a FAISS index, SQLite) — and to the agent
they are all just tools with a name and a schema. That uniformity is the whole
point of MCP. Notice that agent.py and client.py are UNCHANGED from Exercise 2:
only the server grew.

The last two tools set up Lesson 9: check_software_subscription surfaces the
"Webex is over its seat limit" signal, and create_access_request files the request
a human then approves — the approval gate Lesson 9's frameworks orchestrate.

Run:
  python server.py        # serves at http://127.0.0.1:9876/mcp
"""

from pathlib import Path

from mcp.server import MCPServer

import db
import rag

POLICIES_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"

# MCP 2.0: host/port move from the constructor to run() (see bottom of file).
mcp = MCPServer("novaops-assistant")


@mcp.tool()
def list_policies() -> list[str]:
    """List the names of all NovaOps company policies — the official rules and
    requirements (what's allowed, what's required). These are formal policy
    documents, NOT how-to or troubleshooting guides.

    Call this first to see which policies exist, then fetch one with get_policy.
    """
    return sorted(p.stem for p in POLICIES_DIR.glob("*.md"))


@mcp.tool()
def get_policy(name: str) -> str:
    """Return the full text of one NovaOps policy — the official rules and
    requirements on a topic (not step-by-step instructions).

    Args:
        name: A policy name as returned by list_policies, e.g. 'remote_work_policy'.
    """
    path = POLICIES_DIR / f"{name}.md"
    if not path.is_file():
        raise ValueError(f"No policy named {name!r}. Call list_policies for valid names.")
    return path.read_text(encoding="utf-8")


@mcp.tool()
def search_knowledge_base(query: str) -> list[dict]:
    """Search the NovaOps IT knowledge base for articles relevant to a question.

    Use this for how-to and troubleshooting questions — password reset, VPN access,
    MFA, laptop provisioning, and the like. Returns the most relevant articles.

    Args:
        query: A natural-language description of the problem or question.
    """
    return rag.search_kb(query)


@mcp.tool()
def get_employee(query: str) -> list[dict]:
    """Look up NovaOps employees by employee id, email, or (partial) name.

    Args:
        query: An employee id (e.g. 'E009'), an email, or a name to match.
    """
    return db.get_employee(query)


@mcp.tool()
def check_software_subscription(software: str) -> list[dict]:
    """Check a SaaS subscription's seat usage — is it at or over its seat limit?

    Use this when someone can't get access to a tool (e.g. 'Webex says I'm not
    licensed') to see whether seats are available or the subscription is full.

    Args:
        software: The software or vendor name, e.g. 'Webex' or 'Salesforce'.
    """
    return db.check_software_subscription(software)

@mcp.tool()
def check_asset_inventory(asset_type: str, location: str) -> list[dict]:
    """
    - description:
    Find SPARE (available, unassigned) hardware of a given type at a location.
    - cases and example:
    Use this for equipment-availability questions - 'any spare laptops in the US?',
    'is there a monitor available in Israel?'. 
    - limits:
    It reads the asset inventory only;
    - Don't do:
    It does not reserve or assign anything.
    - edge-case:
    if not found:
    An empty list means none are available there.

    Args:
    asset_type: the kind of hardware, e.g. 'Laptop' or 'Monitor'.
    location: The country, e.g. 'Israel', 'United States' (or 'US'), 'UK'.
    """
    return db.check_asset_inventory(asset_type, location)

@mcp.tool()
def list_employee_tickets(employee_id: str) -> list[dict]:
    """
    - description:
    List the IT support tickets an employee has filed, with each ticket's status.
    - examples:
    Use this to answer 'what tickets does E010 have open?' or what's the status of my ticket?
    - returns:
    Return every ticket(open, pending_approval, planned,...) - filter by status in your answer.
    - limits:
    Read-only
    - edge-cases:
    Resolve a name to an id with the get_employee first.

    Args:
    employee_id: the employee id, e.g. 'E010'.
    """
    return db.list_employee_tickets(employee_id)

@mcp.tool()
def create_access_request(
    employee_id: str, software: str, business_justification: str
) -> dict:
    """File an access request for an employee to a system (status: pending_approval).

    This WRITES to the database. Use it after confirming who the employee is
    (get_employee) and that access is warranted. The request is created pending a
    human approval decision — it does not grant access on its own.

    Args:
        employee_id: The employee id the access is for, e.g. 'E010'.
        software: The software or system to request, e.g. 'Webex'.
        business_justification: A short reason for the request.
    """
    return db.create_access_request(employee_id, software, business_justification)

@mcp.tool()
def create_ticket(employee_id: str, subject: str, description: str, category: str) -> dict:
    """
    File a new IT support ticket for an employee_id (status: open).

    This WRITES to the database. 
    Use it when the user reports a technical problem
    or explicitly asks for a ticket - e.g. 'E010 can't connect to VPN',
    'my laptop won't boot'. 
    Do NOT use it for requests to get access to software
    or a license (e.g. 'Webex says I'm not licensed') - use create_access_request for those.
    Resolve a name to an employee id with get_employee first.

    It only files the ticket; it does not fix the problem or assign a person.
    Tell the user the new ticket id and that it is open.

    Args:
        employee_id: The employee the ticket is for, e.g. 'E010'.
        subject: A short one-line summary, e.g. 'Cannot connect to VPN'.
        description: What is happening, in the user's words plus any details.
        category: One of Access, Hardware, Software, Network, Security, Onboarding, HR.
                  Decides the team that works the ticket
    """
    return db.create_ticket(employee_id, subject, description, category)

if __name__ == "__main__":
    # Build the retrieval index up front so the first question isn't slow. The
    # server calls Bedrock (Titan) here — capability, including model calls, lives
    # on the server side, not in the agent.
    print("Building the IT KB index...")
    print(f"Indexed {rag.warm_index()} KB articles.")
    print("NovaOps MCP server → http://127.0.0.1:9876/mcp  (Ctrl-C to stop)")
    mcp.run(transport="streamable-http", host="127.0.0.1", port=9876)
