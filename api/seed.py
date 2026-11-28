"""Create staff accounts.

    python -m api.seed --demo                  # three demo accounts (prints their passwords)
    python -m api.seed EMP_ID "Full Name" engineer|admin|contractor [--ward "Ward 169"]
                                               # one real account; asks for the password
    python -m api.seed --reset EMP_ID          # set a new password for an existing account
    python -m api.seed --list                  # show all staff accounts
"""
import argparse
import getpass
import secrets

from . import auth

DEMO = [("BBMP-ADMIN", "Demo Admin", "admin", None),
        ("BBMP-WE-0421", "Demo Ward Engineer", "engineer", "Ward 169"),
        ("CTR-001", "Demo Contractor", "contractor", None)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("employee_id", nargs="?")
    ap.add_argument("name", nargs="?")
    ap.add_argument("role", nargs="?", choices=auth.STAFF_ROLES)
    ap.add_argument("--ward")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--reset", metavar="EMP_ID")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    auth.init_db()
    if a.list:
        for s in auth.list_staff():
            print(f"{s['role']:<11} {s['employee_id']:<14} {s['name']}{'' if s['active'] else '  (disabled)'}")
        return
    if a.reset:
        auth.reset_password(a.reset, getpass.getpass(f"New password for {a.reset.upper()} (min 8 characters): "))
        print(f"Password changed for {a.reset.upper()}")
        return
    if a.demo:
        existing = {s["employee_id"] for s in auth.list_staff()}
        for emp, name, role, ward in DEMO:
            if emp in existing:
                print(f"{emp} already exists (password unchanged)")
                continue
            pw = secrets.token_urlsafe(9)
            auth.create_staff(emp, name, role, pw, ward)
            print(f"{role:<11} {emp:<14} password: {pw}")
        print("Save these passwords now - they are stored only as hashes.")
        return
    if not (a.employee_id and a.name and a.role):
        ap.error("give EMP_ID NAME ROLE, or --demo")
    pw = getpass.getpass("Password (min 8 characters): ")
    auth.create_staff(a.employee_id, a.name, a.role, pw, a.ward)
    print(f"Created {a.role} {a.employee_id.upper()}")


if __name__ == "__main__":
    main()
