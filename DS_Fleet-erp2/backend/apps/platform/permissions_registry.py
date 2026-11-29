"""
Canonical Permission Registry for Momentum ERP.
Used across backend and frontend to ensure a single source of truth.
"""

ALL_PERMISSIONS = [
    # platform
    ("platform:read", "platform", "read"),
    ("platform:write", "platform", "write"),
    ("users:read", "users", "read"),
    ("users:write", "users", "write"),
    ("audit:read", "audit", "read"),
    ("approvals:read", "approvals", "read"),
    ("approvals:write", "approvals", "write"),
    ("approvals:self_override", "approvals", "self_override"),  # P6: super_admin self-approve with reason
    ("integrations:read", "integrations", "read"),
    ("integrations:write", "integrations", "write"),
    # masterdata
    ("customers:read", "customers", "read"),
    ("customers:write", "customers", "write"),
    ("customers:create", "customers", "create"),              # P2: create new customers
    ("customers:finance_fields", "customers", "finance_fields"),  # P2/P3: edit credit_limit, TRN, etc.
    ("vendors:read", "vendors", "read"),
    ("vendors:write", "vendors", "write"),
    ("fleet:read", "fleet", "read"),
    ("fleet:write", "fleet", "write"),
    ("drivers:read", "drivers", "read"),
    ("drivers:write", "drivers", "write"),
    ("vehicles:update_odometer", "vehicles", "update_odometer"),  # P2: odometer update via dedicated action
    ("locations:read", "locations", "read"),
    ("locations:write", "locations", "write"),
    ("documents:read", "documents", "read"),
    ("documents:write", "documents", "write"),
    # operations
    ("rrr:read", "rrr", "read"),
    ("rrr:write", "rrr", "write"),
    ("jobs:read", "jobs", "read"),
    ("jobs:write", "jobs", "write"),
    ("dispatch:write", "dispatch", "write"),
    ("trips:read", "trips", "read"),
    ("trips:write", "trips", "write"),
    ("trips:verify", "trips", "verify"),
    ("trips:override", "trips", "override"),
    ("exceptions:read", "exceptions", "read"),
    ("exceptions:write", "exceptions", "write"),
    # tracking
    ("tracking:read", "tracking", "read"),
    ("tracking:write", "tracking", "write"),
    # maintenance
    ("maintenance:read", "maintenance", "read"),
    ("maintenance:write", "maintenance", "write"),
    ("inventory:read", "inventory", "read"),
    ("inventory:write", "inventory", "write"),
    ("inventory:adjust", "inventory", "adjust"),
    ("parts:issue", "parts", "issue"),                        # P2: issue parts from store
    ("tyres:read", "tyres", "read"),
    ("tyres:write", "tyres", "write"),
    ("tyres:manage", "tyres", "manage"),                      # P2: full tyre lifecycle management
    ("assets:read", "assets", "read"),
    ("assets:write", "assets", "write"),
    # costs
    ("fuel:read", "fuel", "read"),
    ("fuel:write", "fuel", "write"),
    ("fuel:create", "fuel", "create"),                        # P2: log fuel transactions
    ("expenses:read", "expenses", "read"),
    ("expenses:write", "expenses", "write"),
    ("expenses:reconcile", "expenses", "reconcile"),
    ("trip_expenses:create", "trip_expenses", "create"),      # P2: add expenses from trip sheet
    ("advances:write", "advances", "write"),
    ("advances:issue", "advances", "issue"),                  # P2: issue advance to driver
    ("incentives:write", "incentives", "write"),
    ("cost_allocation:execute", "cost_allocation", "execute"),
    ("costs:allocate", "costs", "allocate"),
    # billing
    ("billing:read", "billing", "read"),
    ("billing:write", "billing", "write"),
    ("tax:manage", "tax", "manage"),
    ("rates:read", "rates", "read"),
    ("rates:write", "rates", "write"),
    ("contracts:read", "contracts", "read"),
    ("contracts:write", "contracts", "write"),
    ("contracts:create", "contracts", "create"),              # P2: create new contracts
    ("ratecards:create", "ratecards", "create"),              # P2: create rate card drafts/lines
    ("ratecards:activate", "ratecards", "activate"),          # P2/P4: activate rate cards
    ("notes:write", "notes", "write"),
    # finance
    ("finance:read", "finance", "read"),
    ("finance:write", "finance", "write"),
    ("finance:configure", "finance", "configure"),
    ("finance:post", "finance", "post"),
    ("finance:close_period", "finance", "close_period"),
    # analytics
    ("analytics:read", "analytics", "read"),
    ("analytics:executive", "analytics", "executive"),
    ("analytics:configure", "analytics", "configure"),
    ("reports:read", "reports", "read"),
    ("reports:export", "reports", "export"),
    ("dashboards:read", "dashboards", "read"),
    ("dashboards:customize", "dashboards", "customize"),
    # crm
    ("crm:read", "crm", "read"),
    ("crm:write", "crm", "write"),
    ("crm:convert", "crm", "convert"),
    ("crm:manage_all", "crm", "manage_all"),
    ("crm:reports", "crm", "reports"),
    ("leads:create", "leads", "create"),
    ("leads:edit", "leads", "edit"),
    ("leads:assign", "leads", "assign"),
    ("followups:manage", "followups", "manage"),
]
