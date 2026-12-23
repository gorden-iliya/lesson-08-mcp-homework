import sys; sys.path.insert(0, "server"); import rag
print(rag.warm_index())
for q in ["I can't connect to the VPN", "reset my MFA"]:
    r = rag.search_kb(q)
    print(q, "->", [(x["article"], x["score"]) for x in r])

print(list(rag.search_kb("vpn")[0]))
