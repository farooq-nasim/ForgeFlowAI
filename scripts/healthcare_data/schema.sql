CREATE SCHEMA IF NOT EXISTS healthcare;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS healthcare.patients (
    patient_id BIGSERIAL PRIMARY KEY,
    mrn TEXT,
    first_name TEXT,
    last_name TEXT,
    gender TEXT,
    date_of_birth DATE,
    phone TEXT,
    email TEXT,
    address_line1 TEXT,
    city TEXT,
    state TEXT,
    zip_code TEXT,
    insurance_provider TEXT,
    insurance_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.doctors (
    doctor_id BIGSERIAL PRIMARY KEY,
    npi TEXT,
    first_name TEXT,
    last_name TEXT,
    specialty TEXT,
    department TEXT,
    phone TEXT,
    email TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.clinical_events (
    clinical_event_id BIGSERIAL PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES healthcare.patients(patient_id),
    doctor_id BIGINT REFERENCES healthcare.doctors(doctor_id),
    encounter_type TEXT,
    diagnosis_code TEXT,
    procedure_code TEXT,
    encounter_date TIMESTAMPTZ,
    discharge_date TIMESTAMPTZ,
    location TEXT,
    status TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.operations_rmc (
    operation_id BIGSERIAL PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES healthcare.patients(patient_id),
    clinical_event_id BIGINT REFERENCES healthcare.clinical_events(clinical_event_id),
    claim_id TEXT,
    payer TEXT,
    cpt_code TEXT,
    icd10_code TEXT,
    charge_amount NUMERIC(12,2),
    allowed_amount NUMERIC(12,2),
    paid_amount NUMERIC(12,2),
    denial_reason TEXT,
    claim_status TEXT,
    billed_date DATE,
    payment_date DATE,
    aging_bucket TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.doctor_notes (
    note_id BIGSERIAL PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES healthcare.patients(patient_id),
    doctor_id BIGINT REFERENCES healthcare.doctors(doctor_id),
    clinical_event_id BIGINT REFERENCES healthcare.clinical_events(clinical_event_id),
    note_type TEXT,
    note_text TEXT,
    sentiment_tag TEXT,
    authored_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.laboratory_results (
    lab_result_id BIGSERIAL PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES healthcare.patients(patient_id),
    doctor_id BIGINT REFERENCES healthcare.doctors(doctor_id),
    clinical_event_id BIGINT REFERENCES healthcare.clinical_events(clinical_event_id),
    test_panel TEXT,
    analyte TEXT,
    result_value TEXT,
    unit TEXT,
    reference_range TEXT,
    abnormal_flag TEXT,
    collected_at TIMESTAMPTZ,
    resulted_at TIMESTAMPTZ,
    report_file_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.radiology_results (
    radiology_result_id BIGSERIAL PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES healthcare.patients(patient_id),
    doctor_id BIGINT REFERENCES healthcare.doctors(doctor_id),
    clinical_event_id BIGINT REFERENCES healthcare.clinical_events(clinical_event_id),
    study_type TEXT,
    body_part TEXT,
    impression TEXT,
    finding_score NUMERIC(5,2),
    modality TEXT,
    captured_at TIMESTAMPTZ,
    report_file_path TEXT,
    image_file_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS healthcare.file_assets (
    asset_id BIGSERIAL PRIMARY KEY,
    patient_id BIGINT NOT NULL REFERENCES healthcare.patients(patient_id),
    source_table TEXT NOT NULL,
    source_id BIGINT NOT NULL,
    file_kind TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size_bytes BIGINT,
    checksum_sha256 TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    is_dirty BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE INDEX IF NOT EXISTS idx_patients_created_at ON healthcare.patients(created_at);
CREATE INDEX IF NOT EXISTS idx_clinical_patient ON healthcare.clinical_events(patient_id);
CREATE INDEX IF NOT EXISTS idx_clinical_doctor ON healthcare.clinical_events(doctor_id);
CREATE INDEX IF NOT EXISTS idx_ops_patient ON healthcare.operations_rmc(patient_id);
CREATE INDEX IF NOT EXISTS idx_ops_event ON healthcare.operations_rmc(clinical_event_id);
CREATE INDEX IF NOT EXISTS idx_notes_patient ON healthcare.doctor_notes(patient_id);
CREATE INDEX IF NOT EXISTS idx_labs_patient ON healthcare.laboratory_results(patient_id);
CREATE INDEX IF NOT EXISTS idx_rad_patient ON healthcare.radiology_results(patient_id);
CREATE INDEX IF NOT EXISTS idx_asset_patient ON healthcare.file_assets(patient_id);

CREATE OR REPLACE FUNCTION healthcare.seed_healthcare_data(
    p_patients BIGINT,
    p_doctors BIGINT,
    p_clinical BIGINT,
    p_operations BIGINT,
    p_notes BIGINT,
    p_labs BIGINT,
    p_radiology BIGINT,
    p_dirty_ratio NUMERIC DEFAULT 0.18
)
RETURNS VOID
LANGUAGE plpgsql
AS $$
DECLARE
    v_patient_min BIGINT;
    v_patient_max BIGINT;
    v_doctor_min BIGINT;
    v_doctor_max BIGINT;
    v_event_min BIGINT;
    v_event_max BIGINT;
BEGIN
    IF p_dirty_ratio < 0 OR p_dirty_ratio > 1 THEN
        RAISE EXCEPTION 'dirty ratio must be between 0 and 1';
    END IF;

    INSERT INTO healthcare.patients (
        mrn, first_name, last_name, gender, date_of_birth, phone, email,
        address_line1, city, state, zip_code, insurance_provider, insurance_id, created_at, is_dirty
    )
    SELECT
        CASE WHEN is_dirty THEN NULL ELSE 'MRN' || to_char(100000000 + g, 'FM999999999') END,
        CASE WHEN is_dirty AND random() < 0.35 THEN NULL ELSE (ARRAY['James','Mary','John','Patricia','Robert','Jennifer','Michael','Linda','David','Elizabeth','Ali','Sara','Nora','Mina','Leo'])[1 + floor(random()*15)] END,
        CASE WHEN is_dirty AND random() < 0.35 THEN '' ELSE (ARRAY['Smith','Johnson','Williams','Brown','Jones','Miller','Davis','Garcia','Wilson','Taylor','Anderson','Thomas'])[1 + floor(random()*12)] END,
        CASE WHEN is_dirty AND random() < 0.40 THEN 'UNKNOWN' ELSE (ARRAY['M','F','O'])[1 + floor(random()*3)] END,
        CASE WHEN is_dirty AND random() < 0.30 THEN (current_date + ((random()*500)::INT))::DATE ELSE (DATE '1940-01-01' + ((random()*30000)::INT))::DATE END,
        CASE WHEN is_dirty AND random() < 0.5 THEN '555-XX-' || (100 + floor(random()*900))::INT ELSE format('(%s) %s-%s', (200 + floor(random()*700))::INT, (100 + floor(random()*900))::INT, (1000 + floor(random()*9000))::INT) END,
        CASE WHEN is_dirty AND random() < 0.5 THEN 'bad.email' ELSE lower('patient' || g || '@examplehealth.org') END,
        CASE WHEN is_dirty AND random() < 0.4 THEN NULL ELSE ((100 + floor(random()*9800))::INT || ' Main St') END,
        (ARRAY['Boston','Dallas','Seattle','Miami','Phoenix','Denver','Austin','Atlanta'])[1 + floor(random()*8)],
        (ARRAY['MA','TX','WA','FL','AZ','CO','TX','GA'])[1 + floor(random()*8)],
        CASE WHEN is_dirty AND random() < 0.45 THEN '000' ELSE lpad((10000 + floor(random()*89999))::TEXT, 5, '0') END,
        (ARRAY['BlueShield','Aetna','United','Cigna','Humana','SelfPay'])[1 + floor(random()*6)],
        CASE WHEN is_dirty AND random() < 0.35 THEN NULL ELSE upper(substr(md5((g * 17)::TEXT), 1, 12)) END,
        now() - (random() * interval '8 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_patients) AS g
    ) s;

    SELECT COALESCE(min(patient_id), 1), COALESCE(max(patient_id), 1) INTO v_patient_min, v_patient_max
    FROM healthcare.patients;

    INSERT INTO healthcare.doctors (
        npi, first_name, last_name, specialty, department, phone, email, created_at, is_dirty
    )
    SELECT
        CASE WHEN is_dirty AND random() < 0.45 THEN NULL ELSE lpad((1000000000 + floor(random()*8999999999))::TEXT, 10, '0') END,
        (ARRAY['Olivia','Liam','Emma','Noah','Ava','Sophia','Mason','Amelia','Henry','Evelyn'])[1 + floor(random()*10)],
        (ARRAY['Walker','Hall','Allen','Young','King','Wright','Scott','Green','Baker','Adams'])[1 + floor(random()*10)],
        (ARRAY['Oncology','Radiology','Pathology','Cardiology','Internal Medicine','Neurology','Orthopedics'])[1 + floor(random()*7)],
        (ARRAY['Cancer Center','Imaging','Emergency','ICU','General Ward','Outpatient'])[1 + floor(random()*6)],
        CASE WHEN is_dirty AND random() < 0.4 THEN 'N/A' ELSE format('(%s) %s-%s', (200 + floor(random()*700))::INT, (100 + floor(random()*900))::INT, (1000 + floor(random()*9000))::INT) END,
        CASE WHEN is_dirty AND random() < 0.4 THEN 'doctor_at_hospital' ELSE lower('doctor' || g || '@examplehealth.org') END,
        now() - (random() * interval '6 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_doctors) AS g
    ) s;

    SELECT COALESCE(min(doctor_id), 1), COALESCE(max(doctor_id), 1) INTO v_doctor_min, v_doctor_max
    FROM healthcare.doctors;

    INSERT INTO healthcare.clinical_events (
        patient_id, doctor_id, encounter_type, diagnosis_code, procedure_code,
        encounter_date, discharge_date, location, status, notes, created_at, is_dirty
    )
    SELECT
        (v_patient_min + floor(random() * GREATEST(v_patient_max - v_patient_min + 1, 1)))::BIGINT,
        CASE WHEN random() < 0.1 THEN NULL ELSE (v_doctor_min + floor(random() * GREATEST(v_doctor_max - v_doctor_min + 1, 1)))::BIGINT END,
        (ARRAY['ER','INPATIENT','OUTPATIENT','TELEHEALTH','FOLLOW_UP'])[1 + floor(random()*5)],
        CASE WHEN is_dirty AND random() < 0.35 THEN 'ZZZ' ELSE (ARRAY['C50.9','C34.1','I10','E11.9','J18.9','N39.0','M54.5'])[1 + floor(random()*7)] END,
        CASE WHEN is_dirty AND random() < 0.35 THEN NULL ELSE (ARRAY['99213','99214','71045','74177','88305','93000'])[1 + floor(random()*6)] END,
        CASE WHEN is_dirty AND random() < 0.25 THEN now() + (random() * interval '120 days') ELSE now() - (random() * interval '5 years') END,
        CASE WHEN is_dirty AND random() < 0.25 THEN now() - (random() * interval '5 years') ELSE now() + (random() * interval '2 days') END,
        (ARRAY['North Campus','South Clinic','West Imaging','Oncology Wing','City Hospital'])[1 + floor(random()*5)],
        (ARRAY['OPEN','CLOSED','PENDING','IN_REVIEW'])[1 + floor(random()*4)],
        CASE WHEN is_dirty AND random() < 0.3 THEN repeat('?', 25) ELSE 'Encounter generated for synthetic healthcare workload.' END,
        now() - (random() * interval '5 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_clinical) AS g
    ) s;

    SELECT COALESCE(min(clinical_event_id), 1), COALESCE(max(clinical_event_id), 1) INTO v_event_min, v_event_max
    FROM healthcare.clinical_events;

    INSERT INTO healthcare.operations_rmc (
        patient_id, clinical_event_id, claim_id, payer, cpt_code, icd10_code,
        charge_amount, allowed_amount, paid_amount, denial_reason, claim_status,
        billed_date, payment_date, aging_bucket, created_at, is_dirty
    )
    SELECT
        (v_patient_min + floor(random() * GREATEST(v_patient_max - v_patient_min + 1, 1)))::BIGINT,
        CASE WHEN random() < 0.15 THEN NULL ELSE (v_event_min + floor(random() * GREATEST(v_event_max - v_event_min + 1, 1)))::BIGINT END,
        CASE WHEN is_dirty AND random() < 0.3 THEN 'CLM-' || g ELSE 'CLM-' || to_char(100000000 + g, 'FM999999999') END,
        (ARRAY['Medicare','Medicaid','BlueShield','Aetna','United','Cigna'])[1 + floor(random()*6)],
        CASE WHEN is_dirty AND random() < 0.3 THEN 'BADCODE' ELSE (ARRAY['99213','99214','71045','74177','88305','93000'])[1 + floor(random()*6)] END,
        (ARRAY['C50.9','C34.1','I10','E11.9','J18.9','N39.0','M54.5'])[1 + floor(random()*7)],
        CASE WHEN is_dirty AND random() < 0.25 THEN -1 * ((50 + random()*9500)::NUMERIC(12,2)) ELSE ((50 + random()*9500)::NUMERIC(12,2)) END,
        ((20 + random()*8000)::NUMERIC(12,2)),
        CASE WHEN is_dirty AND random() < 0.25 THEN ((8000 + random()*2000)::NUMERIC(12,2)) ELSE ((10 + random()*7000)::NUMERIC(12,2)) END,
        CASE WHEN random() < 0.75 THEN NULL ELSE (ARRAY['MISSING_AUTH','CODING_ERROR','INVALID_NPI','TIMELY_FILING'])[1 + floor(random()*4)] END,
        (ARRAY['SUBMITTED','PAID','DENIED','PENDING','APPEALED'])[1 + floor(random()*5)],
        (current_date - (random() * 1000)::INT),
        CASE WHEN random() < 0.5 THEN NULL ELSE (current_date - (random() * 900)::INT) END,
        (ARRAY['0-30','31-60','61-90','91-120','120+'])[1 + floor(random()*5)],
        now() - (random() * interval '4 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_operations) AS g
    ) s;

    INSERT INTO healthcare.doctor_notes (
        patient_id, doctor_id, clinical_event_id, note_type, note_text,
        sentiment_tag, authored_at, created_at, is_dirty
    )
    SELECT
        (v_patient_min + floor(random() * GREATEST(v_patient_max - v_patient_min + 1, 1)))::BIGINT,
        CASE WHEN random() < 0.1 THEN NULL ELSE (v_doctor_min + floor(random() * GREATEST(v_doctor_max - v_doctor_min + 1, 1)))::BIGINT END,
        CASE WHEN random() < 0.2 THEN NULL ELSE (v_event_min + floor(random() * GREATEST(v_event_max - v_event_min + 1, 1)))::BIGINT END,
        (ARRAY['PROGRESS','CONSULT','DISCHARGE','FOLLOWUP','PREOP'])[1 + floor(random()*5)],
        CASE WHEN is_dirty AND random() < 0.4 THEN repeat('lorem ??? ', 50) ELSE
            (ARRAY[
                'Patient reports fatigue and mild shortness of breath. Continue current regimen.',
                'No acute distress. Follow-up imaging recommended within 30 days.',
                'Discussed treatment options and risks. Consent documented.',
                'Symptoms improving after medication adjustment.'
            ])[1 + floor(random()*4)]
        END,
        (ARRAY['neutral','positive','concern','urgent'])[1 + floor(random()*4)],
        CASE WHEN is_dirty AND random() < 0.25 THEN now() + interval '10 days' ELSE now() - (random() * interval '3 years') END,
        now() - (random() * interval '3 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_notes) AS g
    ) s;

    INSERT INTO healthcare.laboratory_results (
        patient_id, doctor_id, clinical_event_id, test_panel, analyte, result_value, unit,
        reference_range, abnormal_flag, collected_at, resulted_at, report_file_path, created_at, is_dirty
    )
    SELECT
        (v_patient_min + floor(random() * GREATEST(v_patient_max - v_patient_min + 1, 1)))::BIGINT,
        CASE WHEN random() < 0.1 THEN NULL ELSE (v_doctor_min + floor(random() * GREATEST(v_doctor_max - v_doctor_min + 1, 1)))::BIGINT END,
        CASE WHEN random() < 0.2 THEN NULL ELSE (v_event_min + floor(random() * GREATEST(v_event_max - v_event_min + 1, 1)))::BIGINT END,
        (ARRAY['CBC','CMP','LFT','Tumor Marker','Lipid Panel','Coagulation'])[1 + floor(random()*6)],
        (ARRAY['WBC','Hemoglobin','Platelets','ALT','AST','CA-125','PSA','Glucose'])[1 + floor(random()*8)],
        CASE WHEN is_dirty AND random() < 0.3 THEN 'N/A' ELSE ((1 + random()*250)::NUMERIC(8,2))::TEXT END,
        (ARRAY['10^3/uL','g/dL','10^9/L','U/L','mg/dL','ng/mL'])[1 + floor(random()*6)],
        (ARRAY['4.0-11.0','12.0-17.5','150-450','7-56','10-40','70-99'])[1 + floor(random()*6)],
        CASE WHEN random() < 0.7 THEN 'N' ELSE (ARRAY['H','L','A'])[1 + floor(random()*3)] END,
        now() - (random() * interval '2 years'),
        CASE WHEN is_dirty AND random() < 0.2 THEN now() - interval '3 years' ELSE now() - (random() * interval '2 years') END,
        NULL,
        now() - (random() * interval '2 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_labs) AS g
    ) s;

    INSERT INTO healthcare.radiology_results (
        patient_id, doctor_id, clinical_event_id, study_type, body_part, impression,
        finding_score, modality, captured_at, report_file_path, image_file_path, created_at, is_dirty
    )
    SELECT
        (v_patient_min + floor(random() * GREATEST(v_patient_max - v_patient_min + 1, 1)))::BIGINT,
        CASE WHEN random() < 0.1 THEN NULL ELSE (v_doctor_min + floor(random() * GREATEST(v_doctor_max - v_doctor_min + 1, 1)))::BIGINT END,
        CASE WHEN random() < 0.25 THEN NULL ELSE (v_event_min + floor(random() * GREATEST(v_event_max - v_event_min + 1, 1)))::BIGINT END,
        (ARRAY['Chest X-Ray','Brain MRI','Abdomen CT','Mammography','PET Scan'])[1 + floor(random()*5)],
        (ARRAY['Chest','Brain','Abdomen','Breast','Lung'])[1 + floor(random()*5)],
        CASE WHEN is_dirty AND random() < 0.35 THEN '' ELSE
            (ARRAY[
                'No focal consolidation. Mild bilateral interstitial markings.',
                'Suspicious lesion noted; correlate with biopsy.',
                'Stable post-treatment appearance with no acute findings.',
                'Progressive mass-like opacity compared to prior study.'
            ])[1 + floor(random()*4)]
        END,
        CASE WHEN is_dirty AND random() < 0.3 THEN (100 + random()*200)::NUMERIC(5,2) ELSE (random()*100)::NUMERIC(5,2) END,
        (ARRAY['XRAY','MRI','CT','PET'])[1 + floor(random()*4)],
        now() - (random() * interval '2 years'),
        NULL,
        NULL,
        now() - (random() * interval '2 years'),
        is_dirty
    FROM (
        SELECT g, (random() < p_dirty_ratio) AS is_dirty
        FROM generate_series(1, p_radiology) AS g
    ) s;
END;
$$;
