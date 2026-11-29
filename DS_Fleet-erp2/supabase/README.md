# Supabase SQL Migrations & Scripts

Momentum Logistics ERP 2.0 database module files.

## Module 1: Platform Foundation

Execute these files in order in your Supabase SQL Editor:

1. **`01_tables.sql`**: All 24 tables, constraints, foreign key indexes, and circular foreign keys (`users` <-> `departments` and audit columns).
2. **`02_functions_triggers.sql`**: Security definer functions (`set_audit_columns`, `audit_row_change`, `user_company_ids`, `has_permission`, `next_document_number`, `get_setting`, `submit_for_approval`, `act_on_approval`, `notify_role`) and their triggers.
3. **`03_rls_policies.sql`**: Row Level Security (RLS) enabled on all 24 tables with strict authenticated policies.
4. **`04_seed_data.sql`**: Default currency (PKR), system roles, permissions, role-permission mappings, alert types, and global system settings.
5. **`05_first_admin_setup.sql`**: Initial bootstrap script to create the initial company, head office branch, department, admin profile, and assign the `super_admin` role. (Replace `<AUTH_USER_ID>` with your Supabase Auth user ID).
6. **`06_verification.sql`**: Verification queries checking RLS status, policy counts, and functional test calls.
