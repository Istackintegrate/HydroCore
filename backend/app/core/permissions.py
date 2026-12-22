"""Permission catalogue and default roles. This is the single source of truth; migrate syncs it to the DB."""

from __future__ import annotations

PERMISSIONS: dict[str, str] = {
    "dashboard:read": "View the executive dashboard",
    "materials:read": "View raw materials and their stock",
    "materials:write": "Register and edit raw materials",
    "stock:issue": "Issue raw materials to production or other use",
    "stock:adjust": "Adjust or write off raw material and finished goods stock",
    "suppliers:read": "View suppliers",
    "suppliers:write": "Register and edit suppliers",
    "procurement:read": "View purchase orders and goods received notes",
    "procurement:write": "Create purchase orders",
    "procurement:approve": "Approve purchase orders",
    "procurement:receive": "Receive goods against purchase orders",
    "supplier_payments:write": "Record payments to suppliers",
    "products:read": "View products and prices",
    "products:write": "Create and edit products and prices",
    "production:read": "View production batches",
    "production:write": "Plan, start and complete production batches",
    "quality:write": "Record water quality tests",
    "quality:approve": "Approve or reject production batches",
    "inventory:read": "View finished goods inventory",
    "customers:read": "View customers and statements",
    "customers:write": "Create and edit customers, credit limits and prices",
    "sales:read": "View sales orders and invoices",
    "sales:write": "Create and confirm sales orders",
    "payments:write": "Record customer payments",
    "expenses:read": "View expenses",
    "expenses:write": "Record expenses",
    "finance:read": "View financial summaries and receivables",
    "distribution:read": "View deliveries, vehicles and drivers",
    "distribution:write": "Schedule, dispatch and confirm deliveries; record returns",
    "equipment:read": "View equipment and maintenance history",
    "equipment:write": "Register equipment and record maintenance and breakdowns",
    "assistant:use": "Ask the AI business assistant (answers only cover data the user may already see)",
    "users:read": "View staff accounts",
    "users:manage": "Create staff accounts, change roles, deactivate accounts",
    "audit:read": "View the audit log",
    "security:read": "View the security command centre",
    "security:manage": "Investigate and resolve security alerts, unlock accounts",
    "wallet:view": "View the company wallet, its balance and its transactions",
    "wallet:manage": "Move money in the company wallet: send, request deposits and withdrawals",
    "settings:manage": "Edit the company profile and settings",
    "payroll:view": "View staff pay records and payroll runs",
    "payroll:manage": "Add pay records and pay all staff from the company wallet",
    "subscription:manage": "Choose a plan and tell HydroCore that the subscription has been paid",
    "platform:manage": "Platform owner only: view, suspend and reactivate every company on HydroCore",
}

# Never granted inside a customer company; only the home (owner) company can hold these.
PLATFORM_ONLY: frozenset[str] = frozenset({"platform:manage"})

# Permissions that need an MFA-verified session when REQUIRE_MFA_FOR_PRIVILEGED is on.
PRIVILEGED: frozenset[str] = frozenset({"users:manage", "security:manage"})

_READ_OPS = {
    "dashboard:read", "materials:read", "suppliers:read", "procurement:read", "products:read",
    "production:read", "inventory:read", "customers:read", "sales:read", "distribution:read", "equipment:read",
    "assistant:use",
}

ROLES: dict[str, tuple[str, frozenset[str]]] = {
    "admin": ("Full access including staff and security administration", frozenset(PERMISSIONS)),
    "manager": ("Runs operations and finance; no staff or security administration", frozenset(
        p for p in PERMISSIONS if p not in {"users:manage", "security:manage", "platform:manage", "wallet:manage", "payroll:view", "payroll:manage", "settings:manage", "subscription:manage"}
    )),
    "storekeeper": ("Raw materials, receiving and stock control", frozenset(_READ_OPS | {
        "materials:write", "stock:issue", "stock:adjust", "procurement:receive", "procurement:write",
        "suppliers:write",
    })),
    "production_supervisor": ("Plans and records production", frozenset(_READ_OPS | {
        "production:write", "stock:issue", "equipment:write",
    })),
    "quality_officer": ("Records quality tests and approves batches", frozenset(_READ_OPS | {
        "quality:write", "quality:approve",
    })),
    "sales_officer": ("Sales, customers and payments received", frozenset(_READ_OPS | {
        "customers:write", "sales:write", "payments:write", "distribution:write",
    })),
    "accountant": ("Finance, expenses and payments", frozenset(_READ_OPS | {
        "expenses:read", "expenses:write", "finance:read", "payments:write", "supplier_payments:write",
        "wallet:view", "payroll:view", "payroll:manage",
    })),
    "viewer": ("Read-only operational view", frozenset(_READ_OPS)),
}


def role_permissions(name: str, *, home: bool) -> frozenset[str]:
    """Permissions a role carries in a given company. Platform-only permissions exist only in the home company."""
    perms = ROLES[name][1]
    return perms if home else frozenset(p for p in perms if p not in PLATFORM_ONLY)
