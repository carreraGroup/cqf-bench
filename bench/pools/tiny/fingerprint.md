# Synthea Pool Fingerprint

- **277 patients**, **357,900 resources**, 1292.1 res/patient (median 648, max 17647)
- Gender {'female': 140, 'male': 137}; age q {'0': 1.0, '0.5': 42.0, '0.9': 75.0, '0.95': 81.0, '0.99': 102.0, '1.0': 103.0}
- Temporal span 1925–2026

## Selectivity spectrum (patient-level prevalence)

### Condition — 214 codes, skew(gini)=0.8107
| code | display | patients % | # res |
|---|---|---:|---:|
| 314529007 | Medication review due (situation) | 100.0% | 2,025 |
| 73595000 | Stress (finding) | 75.81% | 786 |
| 66383009 | Gingivitis (disorder) | 78.34% | 756 |
| 160903007 | Full-time employment (finding) | 76.17% | 696 |
| 160904001 | Part-time employment (finding) | 60.29% | 460 |
| 444814009 | Viral sinusitis (disorder) | 62.82% | 289 |
| 423315002 | Limited social contact (finding) | 49.1% | 263 |
| 422650009 | Social isolation (finding) | 49.1% | 249 |
| 741062008 | Not in labor force (finding) | 41.88% | 237 |
| 18718003 | Gingival disease (disorder) | 50.18% | 231 |

### Observation — 224 codes, skew(gini)=0.723
| code | display | patients % | # res |
|---|---|---:|---:|
| 72514-3 | Pain severity - 0-10 verbal numeric rating [Scor | 100.0% | 6,297 |
| 85354-9 | Blood pressure panel with all children optional | 100.0% | 4,193 |
| 29463-7 | Body Weight | 100.0% | 3,913 |
| 8867-4 | Heart rate | 100.0% | 3,845 |
| 9279-1 | Respiratory rate | 100.0% | 3,845 |
| 8302-2 | Body Height | 100.0% | 3,747 |
| 72166-2 | Tobacco smoking status | 100.0% | 3,716 |
| 39156-5 | Body mass index (BMI) [Ratio] | 96.75% | 3,401 |
| 33914-3 | Glomerular filtration rate [Volume Rate/Area] in | 23.47% | 2,908 |
| 93025-5 | Protocol for Responding to and Assessing Patient | 77.26% | 2,716 |

### Procedure — 274 codes, skew(gini)=0.8431
| code | display | patients % | # res |
|---|---|---:|---:|
| 171207006 | Depression screening (procedure) | 83.39% | 4,499 |
| 710824005 | Assessment of health and social care needs (proc | 77.26% | 2,721 |
| 265764009 | Renal dialysis (procedure) | 3.61% | 2,461 |
| 430193006 | Medication reconciliation (procedure) | 98.19% | 1,922 |
| 428211000124100 | Assessment of substance use (procedure) | 79.42% | 1,888 |
| 103697008 | Patient referral for dental care (procedure) | 93.5% | 1,661 |
| 34043003 | Dental consultation and report (procedure) | 93.5% | 1,633 |
| 243085009 | Oral health education (procedure) | 93.5% | 1,578 |
| 225362009 | Dental care (regime/therapy) | 93.5% | 1,568 |
| 1260009003 | Removal of supragingival plaque and calculus fro | 93.5% | 1,568 |

### MedicationRequest — 122 codes, skew(gini)=0.7975
| code | display | patients % | # res |
|---|---|---:|---:|
| 106892 | insulin isophane, human 70 UNT/ML / insulin, reg | 7.58% | 1,407 |
| 314076 | lisinopril 10 MG Oral Tablet | 18.77% | 1,050 |
| 310798 | Hydrochlorothiazide 25 MG Oral Tablet | 11.55% | 786 |
| 308136 | amLODIPine 2.5 MG Oral Tablet | 8.66% | 724 |
| 209387 | Acetaminophen 325 MG Oral Tablet [Tylenol] | 5.78% | 346 |
| 856987 | Acetaminophen 300 MG / Hydrocodone Bitartrate 5  | 8.3% | 307 |
| 314231 | Simvastatin 10 MG Oral Tablet | 10.11% | 235 |
| 979485 | losartan potassium 25 MG Oral Tablet | 0.72% | 220 |
| 904419 | Alendronic acid 10 MG Oral Tablet | 3.25% | 208 |
| 1860491 | 12 HR Hydrocodone Bitartrate 10 MG Extended Rele | 3.97% | 205 |

### Immunization — 21 codes, skew(gini)=0.6125
| code | display | patients % | # res |
|---|---|---:|---:|
| 140 | Influenza, split virus, trivalent, PF | 99.64% | 2,189 |
| 113 | Td (adult), 5 Lf tetanus toxoid, preservative fr | 69.68% | 196 |
| 208 | COVID-19, mRNA, LNP-S, PF, 30 mcg/0.3 mL dose | 32.13% | 178 |
| 20 | DTaP | 17.69% | 169 |
| 133 | Pneumococcal conjugate PCV 13 | 20.58% | 158 |
| 207 | COVID-19, mRNA, LNP-S, PF, 100 mcg/0.5mL dose or | 27.44% | 152 |
| 10 | IPV | 18.77% | 144 |
| 49 | Hib (PRP-OMP) | 14.08% | 111 |
| 08 | Hep B, adolescent or pediatric | 13.72% | 105 |
| 62 | HPV, quadrivalent | 13.0% | 93 |

### DiagnosticReport — 33 codes, skew(gini)=0.8081
| code | display | patients % | # res |
|---|---|---:|---:|
| 34117-2 | History and physical note | 100.0% | 16,050 |
| 51847-2 | Evaluation + Plan note | 100.0% | 16,050 |
| 55757-9 | Patient Health Questionnaire 2 item (PHQ-2) [Rep | 76.53% | 2,103 |
| 24357-6 | Urinalysis macro (dipstick) panel - Urine | 20.58% | 1,843 |
| 51990-0 | Basic metabolic panel - Blood | 39.35% | 1,809 |
| 24321-2 | Basic metabolic 2000 panel - Serum or Plasma | 10.47% | 1,482 |
| 57698-3 | Lipid panel with direct LDL - Serum or Plasma | 62.09% | 1,451 |
| 69737-5 | Generalized anxiety disorder 7 item (GAD-7) | 82.67% | 1,441 |
| 72109-2 | Alcohol Use Disorder Identification Test - Consu | 63.9% | 873 |
| 82666-9 | Drug Abuse Screening Test-10 [DAST-10] | 66.43% | 867 |

### AllergyIntolerance — 21 codes, skew(gini)=0.4667
| code | display | patients % | # res |
|---|---|---:|---:|
| 609328004 | Allergic disposition (finding) | 20.22% | 56 |
| 264287008 | Animal dander (substance) | 12.64% | 35 |
| 84489001 | Mold (organism) | 11.55% | 32 |
| 260147004 | House dust mite (organism) | 10.11% | 28 |
| 256277009 | Grass pollen (substance) | 10.11% | 28 |
| 782576004 | Tree pollen (substance) | 8.3% | 23 |
| 412071004 | Wheat (substance) | 4.69% | 13 |
| 111088007 | Latex (substance) | 3.97% | 11 |
| 288328004 | Bee venom (substance) | 3.97% | 11 |
| 3718001 | Cow's milk (substance) | 3.97% | 11 |

## Observation numeric values (value-predicate selectivity)

| code | display | unit | n | p50 | p90 | p95 | p99 | max |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 72514-3 | Pain severity - 0-10 verbal numeric rati | {score} | 6,297 | 3.0 | 5.0 | 6.0 | 6.0 | 10.0 |
| 29463-7 | Body Weight | kg | 3,913 | 78.2 | 94.7 | 99.1 | 111.2 | 124.1 |
| 8867-4 | Heart rate | /min | 3,845 | 80.0 | 97.0 | 99.0 | 145.17 | 199.06 |
| 9279-1 | Respiratory rate | /min | 3,845 | 14.0 | 16.0 | 16.0 | 30.661 | 39.782 |
| 8302-2 | Body Height | cm | 3,747 | 166.0 | 181.7 | 184.9 | 189.3 | 195.1 |
| 39156-5 | Body mass index (BMI) [Ratio] | kg/m2 | 3,401 | 27.72 | 30.25 | 30.47 | 35.17 | 41.09 |
| 33914-3 | Glomerular filtration rate [Volume Rate/ | mL/min | 2,908 | 49.496 | 90.289 | 123.8 | 148.19 | 160.43 |
| 74006-8 | Weight difference [Mass difference] --pr | kg | 2,461 | 3.004 | 4.619 | 4.804 | 4.962 | 5.0 |
| 2339-0 | Glucose [Mass/volume] in Blood | mg/dL | 2,373 | 88.13 | 114.73 | 120.34 | 124.04 | 177.87 |
| 6299-2 | Urea nitrogen [Mass/volume] in Blood | mg/dL | 2,373 | 13.47 | 18.56 | 19.3 | 19.88 | 20.0 |
| 38483-4 | Creatinine [Mass/volume] in Blood | mg/dL | 2,373 | 1.86 | 3.84 | 4.96 | 14.56 | 86.88 |
| 49765-1 | Calcium [Mass/volume] in Blood | mg/dL | 2,373 | 9.34 | 10.03 | 10.12 | 10.18 | 10.2 |
