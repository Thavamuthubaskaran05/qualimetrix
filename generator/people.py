"""Reference table: people.

Produces employee_id / email / full_name / role / squad / primary_product /
is_active rows, plus a `dashboard_role` column used by the backend's auth
layer for RBAC (member / squad_lead / manager / leadership). This is an
extra column beyond the ones REQUIREMENTS.md §2.1 lists for `people` —
documented in DECISIONS.md as a deliberate addition: the spec's four RBAC
roles (§2.7) are an org-hierarchy concept distinct from job title (`role`
here is Developer / QA Engineer / Tech Lead), and something has to decide
the mapping deterministically. Keeping it in the generated data, rather
than a hardcoded id list in the backend, keeps the mapping reproducible
per-seed.
"""
from __future__ import annotations

PEOPLE_COUNT = 42
INACTIVE_COUNT = 4

SQUADS = ["Atlas", "Nimbus", "Vertex"]

PRODUCTS = [
    "Atlas Core",
    "Nimbus Billing",
    "Vertex Analytics",
    "Comet Mobile",
    "Orion Docs",
]

SQUAD_HOME_PRODUCT = {
    "Atlas": "Atlas Core",
    "Nimbus": "Nimbus Billing",
    "Vertex": "Vertex Analytics",
}

ROLE_WEIGHTS = [
    ("Developer", 0.58),
    ("QA Engineer", 0.24),
    ("Tech Lead", 0.18),
]

FIRST_NAMES = [
    "Dan", "Oscar", "Priya", "Wei", "Elena", "Marcus", "Fatima", "Tomas",
    "Nina", "Kenji", "Ava", "Liam", "Sofia", "Raj", "Chloe", "Ivan",
    "Maya", "Hassan", "Grace", "Leo", "Amara", "Boris", "Yuki", "Carlos",
    "Ingrid", "Femi", "Zara", "Peter", "Noor", "Diego", "Aisha", "Sven",
    "Lucia", "Omar", "Freya", "Arjun", "Mei", "Gabriel", "Talia", "Victor",
    "Rania", "Erik", "Bianca", "Nikolai", "Sana", "Jonas",
]

LAST_NAMES = [
    "Kim", "Chen", "Okafor", "Nguyen", "Silva", "Novak", "Haddad", "Ivanov",
    "Larsen", "Costa", "Patel", "Sato", "Adeyemi", "Rossi", "Muller",
    "Torres", "Volkov", "Andersen", "Osei", "Bianchi", "Fischer", "Diaz",
    "Petrov", "Yamamoto", "Coelho", "Nilsson", "Abara", "Ferreira", "Braun",
]

DASHBOARD_ROLE_MEMBER = "member"
DASHBOARD_ROLE_SQUAD_LEAD = "squad_lead"
DASHBOARD_ROLE_MANAGER = "manager"
DASHBOARD_ROLE_LEADERSHIP = "leadership"


def _weighted_choice(rng, weighted_options):
    total = sum(w for _, w in weighted_options)
    r = rng.uniform(0, total)
    upto = 0.0
    for option, w in weighted_options:
        upto += w
        if r <= upto:
            return option
    return weighted_options[-1][0]


def generate(rng) -> list[dict]:
    people: list[dict] = []
    used_emails: set[str] = set()
    used_names: set[tuple[str, str]] = set()

    for i in range(1, PEOPLE_COUNT + 1):
        employee_id = f"emp_{i:04d}"

        while True:
            first = rng.choice(FIRST_NAMES)
            last = rng.choice(LAST_NAMES)
            if (first, last) not in used_names:
                used_names.add((first, last))
                break
        full_name = f"{first} {last}"

        base_email = f"{first.lower()}.{last[0].lower()}@qualimetrix.io"
        email = base_email
        suffix = 2
        while email in used_emails:
            email = f"{first.lower()}.{last[0].lower()}{suffix}@qualimetrix.io"
            suffix += 1
        used_emails.add(email)

        role = _weighted_choice(rng, ROLE_WEIGHTS)
        squad = SQUADS[(i - 1) % len(SQUADS)]

        # 70% work primarily on their squad's home product, 30% on something else.
        if rng.random() < 0.7:
            primary_product = SQUAD_HOME_PRODUCT[squad]
        else:
            primary_product = rng.choice(PRODUCTS)

        people.append(
            {
                "employee_id": employee_id,
                "email": email,
                "full_name": full_name,
                "role": role,
                "squad": squad,
                "primary_product": primary_product,
                "is_active": True,
                "dashboard_role": (
                    DASHBOARD_ROLE_SQUAD_LEAD if role == "Tech Lead" else DASHBOARD_ROLE_MEMBER
                ),
            }
        )

    # Mark a deterministic set of people inactive (spread across squads/roles).
    inactive_idxs = sorted(
        rng.sample(range(len(people)), INACTIVE_COUNT)
    )
    for idx in inactive_idxs:
        people[idx]["is_active"] = False

    # Promote exactly two Tech Leads to org-wide RBAC roles: the lowest
    # employee_id Tech Lead becomes `manager` (sees everyone), the next
    # becomes `leadership` (org/squad aggregates only, no per-person rows).
    # Remaining Tech Leads stay `squad_lead`, scoped to their own squad.
    tech_leads = [p for p in people if p["role"] == "Tech Lead"]
    tech_leads.sort(key=lambda p: p["employee_id"])
    if len(tech_leads) >= 1:
        tech_leads[0]["dashboard_role"] = DASHBOARD_ROLE_MANAGER
    if len(tech_leads) >= 2:
        tech_leads[1]["dashboard_role"] = DASHBOARD_ROLE_LEADERSHIP

    return people
