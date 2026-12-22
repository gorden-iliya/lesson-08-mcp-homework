import sys; sys.path.insert(0, "server"); import db
print(db.check_asset_inventory("Laptop", "US"))         # []
print(db.check_asset_inventory("laptops", "Israel"))    # [A005 ...]
print(db.list_employee_tickets("E010"))                 # [T001 ... 'open' ...]
db.list_employee_tickets("E999")                        # ValueError