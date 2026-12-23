# Synthea Pool Fingerprint

- **318 patients**, **359,882 resources**, 1131.7 res/patient (median 632.0, max 16747)
- Gender {'female': 160, 'male': 158}; age q {'0': 1.0, '0.5': 42.0, '0.9': 75.0, '0.95': 82.0, '0.99': 101.0, '1.0': 103.0}
- Temporal span 1925–2026

## Selectivity spectrum (patient-level prevalence)

### Condition — 232 codes, skew(gini)=0.8201
| code | display | patients % | # res |
|---|---|---:|---:|
| 314529007 | Medication review due (situation) | 100.0% | 2,067 |
| 73595000 | Stress (finding) | 76.1% | 821 |
| 66383009 | Gingivitis (disorder) | 80.19% | 794 |
| 160903007 | Full-time employment (finding) | 76.42% | 741 |
| 160904001 | Part-time employment (finding) | 61.95% | 467 |
| 444814009 | Viral sinusitis (disorder) | 66.35% | 334 |
| 423315002 | Limited social contact (finding) | 53.14% | 298 |
| 422650009 | Social isolation (finding) | 52.52% | 281 |
| 741062008 | Not in labor force (finding) | 43.71% | 253 |
| 18718003 | Gingival disease (disorder) | 44.65% | 228 |

### Observation — 230 codes, skew(gini)=0.7176
| code | display | patients % | # res |
|---|---|---:|---:|
| 72514-3 | Pain severity - 0-10 verbal numeric rating [Scor | 100.0% | 5,929 |
| 85354-9 | Blood pressure panel with all children optional | 100.0% | 4,740 |
| 29463-7 | Body Weight | 100.0% | 4,125 |
| 8867-4 | Heart rate | 100.0% | 3,967 |
| 9279-1 | Respiratory rate | 100.0% | 3,967 |
| 8302-2 | Body Height | 100.0% | 3,847 |
| 72166-2 | Tobacco smoking status | 100.0% | 3,847 |
| 39156-5 | Body mass index (BMI) [Ratio] | 96.54% | 3,460 |
| 93025-5 | Protocol for Responding to and Assessing Patient | 77.99% | 2,751 |
| 33914-3 | Glomerular filtration rate [Volume Rate/Area] in | 28.93% | 2,379 |

### Procedure — 294 codes, skew(gini)=0.8391
| code | display | patients % | # res |
|---|---|---:|---:|
| 171207006 | Depression screening (procedure) | 83.65% | 4,621 |
| 710824005 | Assessment of health and social care needs (proc | 77.99% | 2,754 |
| 430193006 | Medication reconciliation (procedure) | 99.69% | 2,020 |
| 103697008 | Patient referral for dental care (procedure) | 94.03% | 1,685 |
| 34043003 | Dental consultation and report (procedure) | 94.03% | 1,683 |
| 243085009 | Oral health education (procedure) | 94.03% | 1,621 |
| 225362009 | Dental care (regime/therapy) | 94.03% | 1,611 |
| 1260009003 | Removal of supragingival plaque and calculus fro | 94.03% | 1,611 |
| 1260010008 | Removal of subgingival plaque and calculus from  | 94.03% | 1,611 |
| 274788003 | Examination of gingivae (procedure) | 94.03% | 1,611 |

### MedicationRequest — 136 codes, skew(gini)=0.8141
| code | display | patients % | # res |
|---|---|---:|---:|
| 314076 | lisinopril 10 MG Oral Tablet | 13.84% | 1,329 |
| 308136 | amLODIPine 2.5 MG Oral Tablet | 10.69% | 975 |
| 106892 | insulin isophane, human 70 UNT/ML / insulin, reg | 4.72% | 964 |
| 310798 | Hydrochlorothiazide 25 MG Oral Tablet | 9.75% | 714 |
| 904419 | Alendronic acid 10 MG Oral Tablet | 4.09% | 482 |
| 206905 | Ibuprofen 400 MG Oral Tablet [Ibu] | 7.23% | 433 |
| 856987 | Acetaminophen 300 MG / Hydrocodone Bitartrate 5  | 8.81% | 381 |
| 860975 | 24 HR Metformin hydrochloride 500 MG Extended Re | 3.77% | 357 |
| 314231 | Simvastatin 10 MG Oral Tablet | 9.75% | 251 |
| 993770 | Acetaminophen 300 MG / Codeine Phosphate 15 MG O | 2.2% | 241 |

### Immunization — 21 codes, skew(gini)=0.6178
| code | display | patients % | # res |
|---|---|---:|---:|
| 140 | Influenza, split virus, trivalent, PF | 100.0% | 2,485 |
| 113 | Td (adult), 5 Lf tetanus toxoid, preservative fr | 70.13% | 233 |
| 20 | DTaP | 18.24% | 196 |
| 133 | Pneumococcal conjugate PCV 13 | 20.13% | 177 |
| 208 | COVID-19, mRNA, LNP-S, PF, 30 mcg/0.3 mL dose | 27.67% | 176 |
| 207 | COVID-19, mRNA, LNP-S, PF, 100 mcg/0.5mL dose or | 27.36% | 174 |
| 10 | IPV | 19.18% | 164 |
| 49 | Hib (PRP-OMP) | 13.84% | 124 |
| 08 | Hep B, adolescent or pediatric | 13.21% | 117 |
| 114 | meningococcal MCV4P | 22.96% | 106 |

### DiagnosticReport — 33 codes, skew(gini)=0.8076
| code | display | patients % | # res |
|---|---|---:|---:|
| 34117-2 | History and physical note | 100.0% | 16,905 |
| 51847-2 | Evaluation + Plan note | 100.0% | 16,905 |
| 55757-9 | Patient Health Questionnaire 2 item (PHQ-2) [Rep | 77.36% | 2,157 |
| 51990-0 | Basic metabolic panel - Blood | 41.19% | 1,762 |
| 69737-5 | Generalized anxiety disorder 7 item (GAD-7) | 83.33% | 1,546 |
| 24357-6 | Urinalysis macro (dipstick) panel - Urine | 14.78% | 1,402 |
| 57698-3 | Lipid panel with direct LDL - Serum or Plasma | 63.21% | 1,382 |
| 58410-2 | CBC panel - Blood by Automated count | 100.0% | 1,102 |
| 24321-2 | Basic metabolic 2000 panel - Serum or Plasma | 6.6% | 1,088 |
| 24323-8 | Comprehensive metabolic 2000 panel - Serum or Pl | 22.96% | 891 |

### AllergyIntolerance — 21 codes, skew(gini)=0.469
| code | display | patients % | # res |
|---|---|---:|---:|
| 609328004 | Allergic disposition (finding) | 19.81% | 63 |
| 264287008 | Animal dander (substance) | 11.32% | 36 |
| 84489001 | Mold (organism) | 10.69% | 34 |
| 256277009 | Grass pollen (substance) | 9.12% | 29 |
| 260147004 | House dust mite (organism) | 8.81% | 28 |
| 782576004 | Tree pollen (substance) | 7.23% | 23 |
| 412071004 | Wheat (substance) | 4.4% | 14 |
| 29046 | Lisinopril | 3.77% | 12 |
| 3718001 | Cow's milk (substance) | 3.77% | 12 |
| 111088007 | Latex (substance) | 3.46% | 11 |

## Observation numeric values (value-predicate selectivity)

| code | display | unit | n | p50 | p90 | p95 | p99 | max |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 72514-3 | Pain severity - 0-10 verbal numeric rati | {score} | 5,929 | 3.0 | 6.0 | 7.0 | 9.0 | 10.0 |
| 29463-7 | Body Weight | kg | 4,125 | 77.2 | 97.7 | 106.4 | 122.5 | 160.2 |
| 8867-4 | Heart rate | /min | 3,967 | 80.0 | 97.0 | 99.0 | 138.05 | 198.92 |
| 9279-1 | Respiratory rate | /min | 3,967 | 14.0 | 16.0 | 16.0 | 30.46 | 38.945 |
| 8302-2 | Body Height | cm | 3,847 | 165.7 | 180.4 | 185.2 | 189.3 | 193.3 |
| 39156-5 | Body mass index (BMI) [Ratio] | kg/m2 | 3,460 | 27.88 | 30.47 | 34.16 | 40.09 | 46.63 |
| 33914-3 | Glomerular filtration rate [Volume Rate/ | mL/min | 2,379 | 65.041 | 126.21 | 140.31 | 152.78 | 159.12 |
| 2339-0 | Glucose [Mass/volume] in Blood | mg/dL | 2,322 | 83.6 | 99.06 | 107.95 | 122.83 | 197.58 |
| 6299-2 | Urea nitrogen [Mass/volume] in Blood | mg/dL | 2,322 | 13.28 | 18.79 | 19.36 | 19.86 | 19.99 |
| 38483-4 | Creatinine [Mass/volume] in Blood | mg/dL | 2,322 | 1.23 | 3.42 | 4.47 | 10.83 | 82.64 |
| 49765-1 | Calcium [Mass/volume] in Blood | mg/dL | 2,322 | 9.36 | 10.04 | 10.13 | 10.18 | 10.2 |
| 2947-0 | Sodium [Moles/volume] in Blood | mmol/L | 2,322 | 140.04 | 143.16 | 143.56 | 143.93 | 144.0 |
