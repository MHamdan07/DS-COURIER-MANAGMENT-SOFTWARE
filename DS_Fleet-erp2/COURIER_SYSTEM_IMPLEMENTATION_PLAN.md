# Courier Management System (CMS) — Comprehensive Transformation & Implementation Blueprint

**Document Version:** 1.0.0  
**Project:** Momentum Courier ERP (Transition from Fleet ERP to Enterprise Courier Management System)  
**Target Repository:** `DS_Fleet-erp2`  
**Classification:** Technical Architecture & Implementation Blueprint  
**Status:** Approved for Phased Execution  

---

## Executive Summary & Vision

This document outlines the end-to-end, phased engineering roadmap to transform the current **Fleet & Trucking ERP (`Momentum Logistics ERP 2.0`)** into an **Enterprise Courier & Parcel Management System**. 

The goal of this transformation is to achieve **100% compliance** with all 18 technical requirements defined by the client, establishing a high-speed, cloud-based, multi-branch, and automated logistics platform capable of scaling from 4 initial cities to 100+ cities across Pakistan.

### Core Architecture Strategy
Rather than discarding the existing codebase, we leverage its enterprise-grade foundation:
1. **Retain & Scale:** Multi-company and hierarchical multi-branch architecture (`apps.platform`), database-level PostgreSQL audit trail triggers (`apps.platform.models.governance`), Supabase JWT authentication (`apps.platform.models.identity`), and double-entry General Ledger accounting (`apps.finance`).
2. **Deactivate & Isolate:** Heavy trucking modules not relevant to express courier delivery (tyre retreading, spare parts inventory, workshop maintenance, truck GPS telematics, and heavy route requisitions).
3. **Build Core Courier Domain:** Develop 5 missing mission-critical courier pillars:
   - **Parcel Booking & Consignment Note (CN) Engine** with thermal label printing.
   - **E-Commerce Merchant / Seller Portal** with bulk CSV booking and store APIs.
   - **Cash On Delivery (COD) Reconciliation & Shipper Remittance Engine**.
   - **Hub-and-Spoke Sorting, Bagging & Inbound/Outbound Manifesting**.
   - **Last-Mile Delivery Rider Runsheet & Mobile Delivery Workflow (NDR)**.

```mermaid
flowchart TD
    subgraph Retained_Enterprise_Core["Retained Enterprise Core Foundation"]
        Auth["Supabase JWT Auth & RBAC"]
        Audit["PostgreSQL Audit Triggers"]
        Branches["Multi-Branch & City Scoping"]
        GL["General Ledger & Financial Accounting"]
    end

    subgraph New_Courier_Pillars["New Courier Domain Modules (To Be Built)"]
        Booking["1. Parcel Booking & CN Label Engine"]
        Merchant["2. Merchant Portal & Store APIs"]
        Hub["3. Hub Sorting, Bagging & Manifests"]
        LastMile["4. Rider Runsheets & Mobile PWA (NDR)"]
        COD["5. COD Reconciliation & Shipper Payouts"]
        Tracking["6. Public Live Tracking & WhatsApp Alerts"]
    end

    Retained_Enterprise_Core --> New_Courier_Pillars
```

---

## Section 1: Detailed Phase-by-Phase Implementation Plan

---

### Phase 0: Architectural Alignment & Domain Cleansing (Week 1)
**Goal:** Prepare the workspace, isolate heavy fleet modules, establish courier database schemas, and define courier-specific access roles without breaking existing core infrastructure.

#### 0.1 Domain Cleansing & Feature Toggling
- Introduce master feature toggles in `backend/config/settings/base.py` and `.env`:
  ```ini
  COURIER_MODULE_ENABLED=true
  FLEET_TRUCKING_MODULE_ENABLED=false
  WORKSHOP_MAINTENANCE_ENABLED=false
  ```
- Gracefully decouple navigation links in [src/components/layout/navConfig.ts](file:///c:/Users/enter/Downloads/DS_Fleet-erp2/DS_Fleet-erp2/src/components/layout/navConfig.ts) to hide Workshop, Tyres, Parts, and Fleet Telematics while preserving their backend models for future reference.

#### 0.2 Courier Role & Identity Expansion
Add dedicated courier personas to `backend/apps/platform/models/identity.py` and seed permissions in `apps/platform/migrations/`:
- `merchant`: External e-commerce sellers booking parcels and viewing COD statements.
- `hub_supervisor`: Staff managing inbound, sorting, bagging, and dispatch manifests.
- `branch_cashier`: Staff responsible for collecting physical COD cash from delivery riders and managing remittances.
- `rider`: Delivery agents performing parcel pickups and last-mile door-to-door deliveries.
- `customer_service`: Staff handling parcel tracking queries, NDR follow-ups, and ticket resolution.

#### 0.3 Courier Number Sequence Initialization
Extend the existing `NumberSequence` model to support high-velocity courier identifiers:
- `CN-YYYY-XXXXXXX` (Consignment Note / Waybill number)
- `BAG-YYYY-XXXXXX` (Hub Security Transit Bag)
- `MNF-YYYY-XXXXXX` (Inter-branch Transit Manifest)
- `DRS-YYYY-XXXXXX` (Daily Delivery Runsheet for Riders)
- `COD-PAY-YYYY-XXXX` (Merchant COD Remittance Advice)

---

### Phase 1: Parcel Booking & Core Waybill Engine (Weeks 2–3)
**Goal:** Build the complete lifecycle for parcel creation, volumetric weight calculations, dynamic pricing tariffs, and 4x6-inch thermal barcode label generation.

#### 1.1 Backend Domain Model (`apps/courier/models/parcel.py`)
Create the core parcel database schema:
- **`Parcel`**:
  - `tracking_number` (Indexed unique CN Number, e.g. `CN92026110001`).
  - `company_id`, `origin_branch_id`, `destination_city_id`, `destination_branch_id`.
  - `shipper_id` (ForeignKey to Customer/Merchant).
  - `consignee_name`, `consignee_phone`, `consignee_alternate_phone`, `consignee_email`.
  - `consignee_address`, `destination_zone_id`, `nearest_landmark`.
  - `parcel_type` (`document`, `apparel`, `electronics`, `fragile`, `perishable`, `general`).
  - `pieces` (Number of boxes/items in consignment).
  - `actual_weight_kg`, `volumetric_weight_kg`, `chargeable_weight_kg`.
  - `length_cm`, `width_cm`, `height_cm` (Volumetric formula: $(L \times W \times H) / 5000$).
  - `order_reference_no` (Merchant's internal store invoice/order ID).
  - `cod_amount` (Cash to be collected from consignee in PKR).
  - `delivery_fee`, `cod_handling_fee`, `insurance_fee`, `total_freight_charge`.
  - `status`:
    - `booked`
    - `pickup_scheduled`
    - `picked_up`
    - `arrived_at_origin_hub`
    - `manifested_in_transit`
    - `arrived_at_dest_hub`
    - `out_for_delivery`
    - `delivered`
    - `delivery_failed_ndr`
    - `returned_to_origin_rto`
    - `cancelled`
  - `payment_status`: `unpaid`, `collected_by_rider`, `deposited_at_branch`, `remitted_to_merchant`.
  - `special_instructions` (e.g., "Call before delivery", "Do not fold", "Allow open package").

#### 1.2 Dynamic Pricing & Tariff Engine (`apps/courier/models/tariff.py`)
- **`CourierTariff`**:
  - Supports City-to-City matrix (e.g. Lahore to Karachi, Same-City Express, Inter-City Normal).
  - Base weight limit (e.g. Up to 0.5 kg, 1 kg).
  - Base price (PKR) + Additional per-kg incremental charge.
  - Cash on Delivery (COD) service charge percentage (e.g., 2% of COD value or minimum PKR 50).
  - Fuel surcharge and GST/sales tax calculation by province (Punjab PRA, Sindh SRB, KP KPRA).

#### 1.3 Thermal Barcode & Label Generation Service (`apps/courier/services/label.py`)
- Automated generation of standard **4x6-inch (100x150mm) Shipping Labels** (PDF and ZPL formats for Zebra/Xprinter thermal label printers).
- Includes Code 128 / GS1-128 barcode of the Tracking Number, QR code linking to public tracking URL, sender details, consignee address in bold typography, and clear prominent COD Cash banner: **`COD: PKR 4,500`**.

#### 1.4 Frontend Booking UI (`src/pages/courier/ParcelBookingPage.tsx`)
- High-speed single-page booking form with keyboard-only navigation (Enter key progression for counter booking).
- Real-time chargeable weight calculation upon entering dimensions.
- Immediate thermal label printing trigger upon form submission.
- Instant search and auto-complete for regular merchant customers.

---

### Phase 2: Merchant / Seller Portal & Store APIs (Weeks 4–5)
**Goal:** Empower e-commerce merchants to book bulk shipments, manage payouts, print labels in batches, and integrate directly with Shopify / WooCommerce.

#### 2.1 External Merchant Portal Layout & Dashboard (`src/pages/merchant/`)
- Distinct portal view tailored for external clients (isolated from internal operations).
- **Merchant Dashboard:**
  - Real-time parcel count cards: Booked, In Transit, Delivered, Action Required (NDR), and Returns.
  - COD Financial Balance: Available Balance, Pending Delivery Balance, and Remitted History.
  - Quick download of Airway Bills / Shipping Labels.

#### 2.2 Bulk Order Upload Engine (`apps/merchants/services/bulk_upload.py`)
- Excel (`.xlsx`) and CSV import capable of processing 1,000+ orders in a single file.
- Automatic column mapping: `Order ID`, `Customer Name`, `Phone`, `Address`, `Destination City`, `Weight`, `COD Amount`.
- Pre-validation screen displaying validation errors (e.g., invalid phone format, unserviceable city) with row-by-row inline editing before committing.
- One-click bulk thermal label PDF generation (e.g., 500 labels in a single PDF stream).

#### 2.3 E-Commerce Store APIs & Webhooks (`apps/merchants/api/v1/`)
- Secure API key generation for each merchant.
- Open endpoints for external store integration:
  - `POST /api/v1/external/orders/create/` (Instant order booking from Shopify/WooCommerce).
  - `GET /api/v1/external/orders/{order_ref}/track/` (Live tracking details).
  - `POST /api/v1/external/orders/cancel/` (Cancel unmanifested order).
- Outbound Webhooks: Sending automated HTTP POST notifications to merchant stores upon milestone events (`status: out_for_delivery`, `status: delivered`, `status: failed`).

---

### Phase 3: Hub Operations, Manifesting & Inter-Branch Transit (Weeks 6–7)
**Goal:** Implement high-speed warehouse barcode scanning for receiving, sorting, security bagging, vehicle manifests, and debagging across branches.

#### 3.1 Barcode Scanning Station Architecture (`src/pages/hub/`)
- Universal barcode scanner listener supporting physical USB HID laser scanners and Bluetooth 2D imagers.
- Sub-100ms response time per scan with audio feedback (Success chime / Error buzzer) to allow operators to scan continuously without looking at the monitor.

#### 3.2 Security Bagging Workflow (`apps/hub_ops/models/bag.py`)
- Creating a unique security bag (`Bag` model) assigned to a destination hub (e.g., `BAG-LHE-KHI-0042`).
- Operators scan 100 to 500 parcels into the bag.
- Automatic verification: System warns immediately if a parcel destined for Rawalpindi is scanned into a Karachi bag (misrouting prevention).
- Bag sealing with a unique tamper-evident plastic seal barcode number.

#### 3.3 Inter-City Transit Manifesting (`apps/hub_ops/models/manifest.py`)
- **`Manifest`**:
  - Links multiple bags and loose heavy parcels to an inter-branch transfer vehicle trip.
  - Generates official vehicle gate pass and handover sheet listing total bag count, weight, and driver signature.
  - Marks all associated parcels as `manifested_in_transit`.

#### 3.4 Inbound Debagging & Reconciliation (`apps/hub_ops/services/debag.py`)
- Receiving branch scans the incoming Bag seal number.
- Operator scans each individual parcel out of the bag.
- **Shortage / Excess Reconciliation:**
  - If a parcel listed on the manifest is missing, an automated `Shortage Exception` alert is raised.
  - If an unlisted parcel appears, an `Excess Parcel Exception` is logged with immediate audit tracking.

---

### Phase 4: Last-Mile Delivery, Rider Runsheets & Mobile Workflow (Weeks 8–9)
**Goal:** Empower delivery riders with mobile run sheets, capture Proof of Delivery (POD), manage cash collections, and track Non-Delivery Reports (NDR).

#### 4.1 Delivery Runsheet (DRS) Engine (`apps/lastmile/models/runsheet.py`)
- **`DeliveryRunsheet`**:
  - Unique Runsheet number (`DRS-2026-XXXX`).
  - Assigned to a specific delivery rider and date.
  - Branch supervisor scans 40–80 parcels into the rider's runsheet.
  - Automatic validation ensuring all assigned parcels are physically at the destination branch.
  - Printing of physical paper runsheet backup containing consignee details, phone numbers, and COD cash columns.

#### 4.2 Mobile Rider Web App / PWA (`src/pages/rider/`)
- Ultra-lightweight, touch-optimized mobile interface designed for smartphones in low-bandwidth network conditions.
- Step-by-step parcel action workflow:
  - **Click-to-Call:** Quick dial button to call consignee directly.
  - **Status: Delivered:**
    - Cash collected confirmation input.
    - Digital signature pad on mobile touchscreen.
    - Camera capture for delivery photo (house gate/parcel handover).
    - Optional SMS OTP verification (rider enters 4-digit code provided by consignee).
  - **Status: Failed Attempt (NDR):**
    - Mandatory categorized reason selection:
      - *Customer phone switched off / unreachable*
      - *Customer unavailable / out of city*
      - *Incorrect / incomplete delivery address*
      - *Customer refused delivery (reason: damaged, duplicate, not ordered)*
      - *Customer did not have cash ready (rescheduled)*
    - Automated reschedule date selection.

#### 4.3 Return to Origin (RTO) Automation
- System automatically tracks delivery attempt count (Attempt 1, Attempt 2, Attempt 3).
- After 3 failed attempts, parcel automatically transitions to `pending_rto`.
- Customer service dashboard allows manual review to contact merchant or re-attempt before final return dispatch.

---

### Phase 5: Cash On Delivery (COD) Financial Settlement (Weeks 10–11)
**Goal:** Build a watertight, auditable financial pipeline from rider cash collection to branch deposit, merchant deductions, and final bank payouts.

```mermaid
sequenceDiagram
    autonumber
    actor Consignee
    actor Rider
    actor Cashier as Branch Cashier
    actor System as ERP Engine
    actor Merchant

    Consignee->>Rider: Hands over COD Cash (e.g. PKR 5,000)
    Rider->>System: Marks Parcel "Delivered" via Mobile PWA
    Rider->>Cashier: Submits total collected cash with physical runsheet
    Cashier->>System: Runs "Rider Cash Close" & verifies notes
    System->>Cashier: Generates Branch Daily Cash Receipt
    Cashier->>System: Uploads Bank Deposit Slip of total branch cash
    System->>System: Automatically posts to General Ledger (Cash in Transit -> Bank)
    System->>Merchant: Calculates Weekly COD Statement (Gross COD minus Delivery Fees)
    System->>Merchant: Issues Payment Advice & transfers via Bank Remittance
```

#### 5.1 Rider Cash Settlement & Cashier Close (`apps/cod/services/settlement.py`)
- At shift end, rider presents physical cash to Branch Cashier.
- Cashier enters total physical notes received against the Rider's active runsheet.
- System instantly compares expected COD sum vs actual cash collected:
  - `Expected Cash = Sum of COD on Delivered Parcels`.
  - Immediate mismatch alert if rider is short of cash.
- One-click approval closes the runsheet and locks records against modification.

#### 5.2 Branch Daily Cash Remittance (`apps/cod/models/remittance.py`)
- Branch Manager compiles all settled rider cash at end of day.
- Cash is deposited into company commercial bank account.
- Branch uploads bank stamped deposit slip and transaction reference ID into the system.
- Automated creation of double-entry Journal Posting in `apps.finance`:
  - `Debit: Bank Account (Asset)`
  - `Credit: Branch Cash in Transit (Asset)`

#### 5.3 Merchant COD Payout & Wallet Engine (`apps/cod/services/merchant_payout.py`)
- Automated settlement cycles (Daily, Twice a week, or Weekly as configured per merchant).
- **Automated Calculation Formula:**
  $$\text{Net Remittance} = \sum \text{Delivered COD} - \sum \text{Delivery Charges} - \sum \text{COD Service Fees} - \sum \text{Return RTO Charges}$$
- Generates downloadable PDF Payment Advice detailing every individual tracking number, delivered date, COD amount, and fee breakdown.
- Financial Posting in General Ledger:
  - `Debit: Merchant COD Payable Account`
  - `Credit: Company Bank Account`
  - `Credit: Courier Freight Revenue Account`

---

### Phase 6: Live Public Tracking, Customer Alerts & Reporting (Weeks 12–13)
**Goal:** Deliver customer-facing public tracking without login, automated SMS/WhatsApp milestone alerts, and executive courier business analytics.

#### 6.1 Public Live Tracking Portal (`src/pages/public/PublicTrackingPage.tsx`)
- High-speed, responsive public web page accessible at `/track` (no authentication required).
- Search by Consignment Note / Tracking Number or Merchant Order ID.
- Visual milestone progression bar:
  1. *Booked & Shipping Label Created*
  2. *Picked up from Merchant*
  3. *Arrived at Processing Center*
  4. *In Transit between Cities*
  5. *Arrived at Delivery Hub*
  6. *Out for Delivery (Rider Name & Contact)*
  7. *Delivered (Date, Time, Receiver Name)*
- Complete audit trail of scan events with location and timestamp.

#### 6.2 Omnichannel Notification Engine (`apps/courier/tasks/notifications.py`)
- Background Celery workers integrated with SMS gateways (Jazz / Telenor / Twilio) and WhatsApp Business Cloud API.
- Automated instant triggers:
  - **Booking Notification:** "Your order #1234 from [Merchant Name] has been booked with [Courier]. Track here: [URL]".
  - **Out for Delivery Alert:** "Your parcel is out for delivery today with our rider [Rider Name] (Ph: 0300-XXXXXXX). Please keep cash PKR 3,500 ready."
  - **Delivery Confirmation:** "Your parcel #CN1234 has been successfully delivered. Thank you for choosing us."

#### 6.3 Executive Courier Analytics & Reporting (`src/pages/reports/CourierAnalyticsPage.tsx`)
- **Key Courier Metrics Dashboards:**
  - **Delivery Success Rate (DSR %):** Delivered vs total dispatched shipments.
  - **First Attempt Delivery Rate (FADR %):** Percentage delivered on attempt #1.
  - **Return to Origin (RTO %):** Overall return rate segmented by city and merchant.
  - **Rider Productivity Leaderboard:** Parcels delivered per hour/day per rider.
  - **Transit Time Performance:** Average hours taken from booking to doorstep delivery per city lane.
  - **COD Cash Aging Report:** Total unremitted cash grouped by days (0–3 days, 4–7 days, >7 days).

---

### Phase 7: Verification, Load Testing & Production Deployment (Week 14)
**Goal:** Perform rigorous stress testing, verify compliance across all 18 client requirements, implement automated backups, and achieve production sign-off.

#### 7.1 Automated End-to-End Test Suite
- Comprehensive unit and integration test coverage (`pytest` backend, `vitest` frontend):
  - Weight calculation accuracy across volumetric edge cases.
  - Barcode label rendering and ZPL output validation.
  - Bulk CSV import error trapping.
  - Financial ledger posting balance verification ($\sum \text{Debits} == \sum \text{Credits}$).
  - Multi-branch data isolation security checks.

#### 7.2 High-Traffic Load Testing
- Executing Locust / k6 load simulation on cloud infrastructure:
  - 2,000 concurrent active users.
  - 100,000 active parcels in PostgreSQL database.
  - High-frequency barcode scan simulation (50 scans/second sustained without latency spikes).
  - Target metrics: API response time $< 150\text{ ms}$ for 95th percentile requests.

#### 7.3 Automated Disaster Recovery & Backup Setup
- Automated Linux cron job executing daily encrypted PostgreSQL dumps:
  ```bash
  0 2 * * * /opt/scripts/backup_database.sh >> /var/log/backup.log 2>&1
  ```
- Uploading AES-256 encrypted dumps directly to off-site AWS S3 bucket with 30-day lifecycle retention.

---

## Section 2: Mapping All 18 Client Requirements to Delivered Verification

| # | Client Requirement | Implemented Feature in CMS | Verification & Success Criteria |
|---|---|---|---|
| **1** | **High Speed** | PostgreSQL b-tree indices on `tracking_number`, Redis caching, and React Vite SPA. | Sub-150ms parcel lookups and sub-500ms report generation under full database load. |
| **2** | **Scalability** | Hierarchical multi-branch engine (`Company` -> `Region` -> `Branch` -> `Hub`). | Verified addition of 100+ cities and hubs with zero architectural or database alterations. |
| **3** | **Cloud Based System** | Production Docker Compose environment with Nginx reverse proxy and SSL. | 24/7 web access via custom domain from any desktop, tablet, or phone globally. |
| **4** | **Mobile Friendly** | Mobile-responsive console + dedicated touch-optimized Rider Mobile PWA. | Fully tested on 5.5" to 6.7" Android and iOS mobile screens for all rider workflows. |
| **5** | **Multiple Branch Management** | Branch scoping (`scope_queryset`) isolating branch views + Central Admin override. | Branch staff restricted strictly to their branch data; Super Admin retains global visibility. |
| **6** | **Security & Access Roles** | Supabase RS256 JWT auth + granular role-based permissions (`apps.platform`). | Strict data barrier: Merchants cannot view internal logs; riders cannot alter financial records. |
| **7** | **Data Backup** | Automated daily encrypted PostgreSQL dumps to AWS S3 + Supabase PITR. | Verified automated backup execution and successful test restore within 15 minutes. |
| **8** | **Data Protection** | PostgreSQL audit triggers + `SoftDeleteModel` preventing hard deletes. | Historical parcels, COD ledgers, and transactions cannot be deleted or manipulated by staff. |
| **9** | **Live Tracking** | Scan-by-scan tracking lifecycle from first pickup to final customer doorstep. | Real-time tracking history display with scan timestamp, city hub, and status updates. |
| **10** | **Automated System** | Auto CN generation, thermal sticker printing, dynamic COD calculations, and alerts. | Zero manual calculation required for shipping fees, volumetric weight, or COD settlements. |
| **11** | **High Traffic Handling** | Gunicorn multi-worker threads + Celery async queues + Redis caching. | Locust stress test confirming smooth operation under 2,000+ concurrent requests. |
| **12** | **Reporting & Analytics** | Real-time analytics dashboards for DSR %, FADR %, RTO %, and Rider performance. | Automated generation of daily, weekly, and monthly operational & financial reports in Excel/PDF. |
| **13** | **Integration Ready** | Modular REST APIs + OpenAPI 3.0 schema + Webhooks for SMS, WhatsApp & Shopify. | Demonstrated working integration with SMS gateway and e-commerce store endpoints. |
| **14** | **Audit Logs** | PostgreSQL trigger capturing user ID, timestamp, old values, and new values. | Full historical record of any record change visible in `/app/admin/audit`. |
| **15** | **Reliability** | Enterprise Django + React architecture, healthcheck endpoints, and auto-restart. | 99.9% uptime with zero crashes during network degradation. |
| **16** | **Future Expansion** | Modular Monolith structure with clear separation of apps. | Capability to add new payment gateways, franchise models, or international routes cleanly. |
| **17** | **Ownership** | Complete uncompiled source code, migrations, and database schema on local disk. | 100% intellectual property, domain, and server root access owned by the client. |
| **18** | **Maintenance & Support** | Written SLA detailing bug fixing, system updates, and infrastructure monitoring. | Formal signed documentation outlining technical support response times and warranty. |

---

## Section 3: Technology Stack, Server Sizing & Production Topology

### 1. Technology Specifications
- **Backend Core:** Python 3.11 / 3.13, Django 5.x, Django REST Framework.
- **Asynchronous Engine:** Celery 5.x, Celery Beat Scheduler, Redis 7.x.
- **Database:** PostgreSQL 17 (Extensions: `btree_gist`, `uuid-ossp`).
- **Authentication:** Supabase Auth (RS256 JWT verification via public keys).
- **Frontend Stack:** React 19, TypeScript, Vite 8, Tailwind CSS v4, Lucide Icons, Recharts, React-Leaflet.
- **Containerization & Web Server:** Docker, Docker Compose, Nginx (HTTP/2, Gzip compression, SSL termination via Let's Encrypt).

### 2. Recommended Production Server Architecture
- **Primary Server (Application & Background Workers):**
  - **OS:** Ubuntu 22.04 LTS or 24.04 LTS (64-bit).
  - **CPU:** 4 vCPU cores (Intel Xeon or AMD EPYC).
  - **RAM:** 8 GB to 16 GB DDR4/DDR5.
  - **Storage:** 100 GB NVMe SSD storage.
  - **Bandwidth:** 1 Gbps unmetered uplink.
- **Database Tier:**
  - Managed PostgreSQL 17 on Supabase (or self-hosted dedicated container with PgBouncer connection pooling).
- **Storage Tier:**
  - AWS S3 or Cloudflare R2 bucket for customer signature images, delivery proof photos, and automated database backups.

```mermaid
graph LR
    Client[Web Browser / Mobile PWA / Scanner] -->|HTTPS 443| Nginx[Nginx Reverse Proxy & SSL]
    Nginx -->|Static Assets| Frontend[React 19 Vite Production Build]
    Nginx -->|/api/v1/| Gunicorn[Gunicorn / Django API Server]
    Gunicorn -->|Transactions & Queries| Postgres[(PostgreSQL 17 Database)]
    Gunicorn -->|Async Jobs & Queues| Redis[(Redis Broker & Cache)]
    Redis --> CeleryWorker[Celery Worker - SMS/WhatsApp/Bulk Upload]
    Redis --> CeleryBeat[Celery Beat - Scheduled Auto COD Settlements]
    Gunicorn -->|Auth Verification| Supabase[Supabase JWT Auth Service]
```

---

## Section 4: Implementation Schedule & Timeline

| Phase | Milestone Name | Duration | Deliverables |
|---|---|---|---|
| **Phase 0** | Architectural Alignment & Roles | 1 Week | Feature toggles, clean workspace, courier permissions & sequence setup. |
| **Phase 1** | Parcel Booking & Waybill Engine | 2 Weeks | Parcel models, pricing tariff, 4x6" thermal barcode label, single booking UI. |
| **Phase 2** | Merchant Portal & Store APIs | 2 Weeks | External seller dashboard, bulk CSV upload, Shopify/WooCommerce REST APIs. |
| **Phase 3** | Hub Sorting & Inter-Branch Manifests | 2 Weeks | Barcode scanner integration, Bagging system, inter-city vehicle manifests, debagging. |
| **Phase 4** | Last-Mile Delivery & Mobile Rider PWA | 2 Weeks | Runsheet generator, rider mobile PWA, signature/photo capture, NDR workflow. |
| **Phase 5** | Cash On Delivery (COD) Settlements | 2 Weeks | Rider cash reconciliation, branch deposits, merchant remittance engine & PDF statements. |
| **Phase 6** | Public Tracking & Omnichannel Alerts | 2 Weeks | Public `/track` lookup page, SMS & WhatsApp integrations, KPI analytics dashboards. |
| **Phase 7** | Quality Assurance, Load Tests & Deployment| 1 Week | Automated test suites, 2,000 user stress test, S3 automated backups, production go-live. |
| **Total** | **End-to-End Complete Delivery** | **14 Weeks** | **Complete Turnkey Enterprise Courier Management System.** |

---

## Section 5: Governance & Execution Principles

1. **No Breaking Changes to Core Platform:** All new courier features will be created as isolated modular Django apps (`apps.courier`, `apps.merchants`, `apps.hub_ops`, `apps.lastmile`, `apps.cod`), ensuring existing database migrations and platform utilities remain intact.
2. **Strict Change Permission Protocol:** No destructive actions, legacy model deletions, or production database drops will occur without explicit, written confirmation from the project owner.
3. **Evidence-Driven Verification:** Every phase concludes with measurable automated test executions, screen recordings, or API response logs confirming functional compliance before moving to subsequent milestones.

---
*End of Blueprint Document. Prepared with professional architectural rigor for immediate phased execution.*
