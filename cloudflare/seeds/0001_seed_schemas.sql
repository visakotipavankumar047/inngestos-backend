-- Idempotent seed for all 6 construction schemas in remote Cloudflare D1

INSERT OR IGNORE INTO schemas (id, name, description) VALUES
  ('sch_subcontractors', 'Subcontractors', 'Partner trade companies, primary contacts, tax IDs, and workforce size.'),
  ('sch_workers', 'Workers', 'Crew members, site assignments, email contacts, and badge IDs.'),
  ('sch_projects', 'Construction Projects', 'Sites, schedules, budgets, managers, and status tracking.'),
  ('sch_certifications', 'Certifications', 'Safety certificates, issuing authorities, holders, and expiry dates.'),
  ('sch_equipment', 'Equipment', 'Fleet asset IDs, availability flags, maintenance, and location.'),
  ('sch_companies', 'Companies', 'Legal entities, billing details, regions, and vendor status.');

INSERT OR IGNORE INTO schema_versions (id, schema_id, version) SELECT 'sv_subcontractors_1', id, 1 FROM schemas WHERE name = 'Subcontractors';
INSERT OR IGNORE INTO schema_versions (id, schema_id, version) SELECT 'sv_workers_1', id, 1 FROM schemas WHERE name = 'Workers';
INSERT OR IGNORE INTO schema_versions (id, schema_id, version) SELECT 'sv_projects_1', id, 1 FROM schemas WHERE name = 'Construction Projects';
INSERT OR IGNORE INTO schema_versions (id, schema_id, version) SELECT 'sv_certifications_1', id, 1 FROM schemas WHERE name = 'Certifications';
INSERT OR IGNORE INTO schema_versions (id, schema_id, version) SELECT 'sv_equipment_1', id, 1 FROM schemas WHERE name = 'Equipment';
INSERT OR IGNORE INTO schema_versions (id, schema_id, version) SELECT 'sv_companies_1', id, 1 FROM schemas WHERE name = 'Companies';

INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_ext', sv.id, 'external_id', 'string', 0, 1, '["id","steuer_id","tax_id"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_name', sv.id, 'company_name', 'string', 1, 0, '["firmenname","firma","company"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_contact', sv.id, 'contact_person', 'string', 1, 0, '["ansprechpartner","contact"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_email', sv.id, 'email', 'email', 1, 1, '["e-mail","mail"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_emp', sv.id, 'employee_count', 'integer', 0, 0, '["mitarbeiteranzahl","staff"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_trade', sv.id, 'trade_category', 'string', 0, 0, '["gewerk","trade"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_sub_cert', sv.id, 'certification_expiry', 'date', 0, 0, '["zertifikat_ablauf","ablaufdatum"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Subcontractors' AND sv.version = 1;

INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_wrk_id', sv.id, 'external_id', 'string', 0, 1, '["badge_id","id"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Workers' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_wrk_name', sv.id, 'full_name', 'string', 1, 0, '["name","mitarbeiter"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Workers' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_wrk_email', sv.id, 'email', 'email', 1, 1, '["e-mail","mail"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Workers' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_wrk_role', sv.id, 'role', 'string', 0, 0, '["position","rolle"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Workers' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_wrk_site', sv.id, 'site_code', 'string', 0, 0, '["site","baustelle"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Workers' AND sv.version = 1;

INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_prj_id', sv.id, 'external_id', 'string', 0, 1, '["project_id","projekt_id"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Construction Projects' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_prj_name', sv.id, 'project_name', 'string', 1, 0, '["projektname","name"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Construction Projects' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_prj_lead', sv.id, 'site_lead', 'string', 0, 0, '["bauleiter","lead"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Construction Projects' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_prj_start', sv.id, 'start_date', 'date', 0, 0, '["start","beginn"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Construction Projects' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_prj_budget', sv.id, 'budget', 'number', 0, 0, '["budget_eur","cost"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Construction Projects' AND sv.version = 1;

INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_crt_id', sv.id, 'external_id', 'string', 0, 1, '["cert_id","zertifikat_nr"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Certifications' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_crt_holder', sv.id, 'holder_name', 'string', 1, 0, '["inhaber","holder"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Certifications' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_crt_type', sv.id, 'cert_type', 'string', 1, 0, '["type","typ"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Certifications' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_crt_issuer', sv.id, 'issuer', 'string', 0, 0, '["aussteller","authority"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Certifications' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_crt_exp', sv.id, 'expiry_date', 'date', 0, 0, '["gueltig_bis","valid_until"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Certifications' AND sv.version = 1;

INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_eq_id', sv.id, 'external_id', 'string', 0, 1, '["asset_id","id"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Equipment' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_eq_model', sv.id, 'model_name', 'string', 1, 0, '["model","modell"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Equipment' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_eq_cat', sv.id, 'category', 'string', 0, 0, '["kategorie","type"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Equipment' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_eq_loc', sv.id, 'location', 'string', 0, 0, '["standort","site"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Equipment' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_eq_avail', sv.id, 'available', 'boolean', 0, 0, '["verfuegbar","is_available"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Equipment' AND sv.version = 1;

INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_cmp_id', sv.id, 'external_id', 'string', 0, 1, '["company_id","steuer_id"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Companies' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_cmp_name', sv.id, 'company_name', 'string', 1, 0, '["firmenname","name"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Companies' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_cmp_email', sv.id, 'email', 'email', 0, 0, '["e-mail","billing_email"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Companies' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_cmp_phone', sv.id, 'phone', 'string', 0, 0, '["telefon","tel"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Companies' AND sv.version = 1;
INSERT OR IGNORE INTO schema_fields (id, schema_version_id, field_name, data_type, is_required, is_unique, aliases)
SELECT 'sf_cmp_city', sv.id, 'city', 'string', 0, 0, '["stadt","region"]' FROM schema_versions sv JOIN schemas s ON s.id = sv.schema_id WHERE s.name = 'Companies' AND sv.version = 1;
