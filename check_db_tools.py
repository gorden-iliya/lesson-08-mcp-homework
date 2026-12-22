import sys; sys.path.insert(0, "server"); import db
print(db.check_asset_inventory("Laptop", "US"))         # []
print(db.check_asset_inventory("laptops", "Israel"))    # [A005 ...]
print(db.list_employee_tickets("E010"))                 # [T001 ... 'open' ...]
try:
    db.list_employee_tickets("E999")                        # ValueError
except ValueError as e:
    print("OK, error as expected: ", e)

print(db.create_ticket("E010", "VPN not connectong", "Can't connect to the VPN.", "Network"))   # TCK-0001, open, IT
print(db.create_ticket("E010", "x", "y", "Network")["ticket_id"])                               # TCK-0002
print(db.create_ticket("E017", "Phishing", "y", "security")["assigned_team"])                   # Security
print(db.create_ticket("E017", "Chair", "y", "Facilities")["assigned_team"])                    # IT (fallback)
print([t["ticket_id"] for t in db.list_employee_tickets("E010")])                               # TCK-0002, TCK-0001, T001
try:
    db.create_ticket("E999", "a", "b", "Access")                                                    # ValueError (employee does not exist)
except ValueError as e:
    print("OK, error as expected: ", e)