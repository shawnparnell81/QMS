# Product Master Requirements

## Purpose

Defines requirements for managing product master data, including part numbers, product families, customer-specific requirements, and product realization records.

## Requirements

### PM-01 Product Identification
Each product shall be assigned a unique part number and shall be associated with:
- Product name and description
- Customer name and customer part number (where applicable)
- Product family / commodity
- Manufacturing process sequence
- Applicable standards and customer-specific requirements

### PM-02 Product Realization Records
For each product, the QMS shall maintain records of:
- Design inputs and outputs (APQP/PPAP where applicable)
- Process flow diagrams
- Control plans
- PFMEA and control plan linkage
- First Article Inspection (FAI) results
- Validation and verification evidence

### PM-03 Product Status
Each product instance shall carry a status indicating its lifecycle phase (e.g., development, prototype, pre-production, production, obsolete).

### PM-04 Customer-Specific Requirements
Customer-specific requirements shall be documented per customer and linked to affected products. Changes to CSRs shall trigger a review of affected control plans and PFMEAs.

## Traceability

Product records shall be traceable to nonconformances, CAPAs, audits, and calibration records affecting the product.