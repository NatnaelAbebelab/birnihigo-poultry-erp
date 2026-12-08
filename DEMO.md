# Birnihigo ERP demo

OB Poultry, extended for **Birnihigo Integrated Farms PLC** (Awash Sebat, Afar): one ERPNext v16 system covering the
whole chain from parent stock to the Baraka Premium Chicken pack. It also covers the BIOS outgrower scheme and the
rendering and waste-recovery loop.

> All figures, names and prices in the demo data are illustrative. Flock sizes, growing-charge rates, outgrower names
> and site layout are assumptions made for the demo. They are not Birnihigo's real data.

## 1. Run it on Windows

**You need:** Docker Desktop (WSL 2 backend) with at least **6 GB RAM** and **15 GB disk** allotted
(*Settings → Resources*), plus an internet connection for the first build.

1. Start Docker Desktop and wait until it shows *Engine running*.
2. In this folder, double-click **`docker\start-demo.cmd`**. Or, from PowerShell:

   ```powershell
   cd C:\Users\user\Documents\Projects\job-projects\ob-poultry
   powershell -ExecutionPolicy Bypass -File docker\start-demo.ps1
   ```

3. The first run builds the image and loads the demo data, which takes 10–20 minutes. When it finishes, it prints
   **Ready** and opens <http://localhost:8080>.

| Login | Password | Sees |
|---|---|---|
| `Administrator` | `admin` | Everything |
| `manager@birnihigo.demo` | `Birnihigo@2026` | Farm Manager: everything in Poultry, plus stock and accounts |
| `qa@birnihigo.demo` | `Birnihigo@2026` | Processing Supervisor: processing, cold chain, rendering |
| `bios@birnihigo.demo` | `Birnihigo@2026` | BIOS Field Officer: outgrowers, input issues, settlements |
| `attendant@birnihigo.demo` | `Birnihigo@2026` | Shed Attendant: daily logs only |
| `qamanager@birnihigo.demo` | `Birnihigo@2026` | QA Manager: approves processing lots (HACCP release) |
| `biosmanager@birnihigo.demo` | `Birnihigo@2026` | BIOS Manager: first approval on settlements |
| `finance@birnihigo.demo` | `Birnihigo@2026` | Finance Manager: final approval on settlements |
| `store@birnihigo.demo` | `Birnihigo@2026` | Store Keeper: approves input issues to outgrowers |

`manager@` holds every role, so a solo presenter can click through all approval steps from one login.

| Task | Command |
|---|---|
| Stop (keeps data) | `docker\stop-demo.ps1` |
| Start again | `docker\start-demo.cmd` (under a minute) |
| Wipe and reload fresh data dated today | `docker\reset-demo.ps1`, then start again |
| Port 8080 already taken | `$env:HTTP_PORT=8090` before `start-demo.ps1` |
| Watch setup progress | `docker compose -f docker/compose.yaml logs -f create-site` |

The demo data is generated relative to the day it is loaded, so "today" always has fresh daily logs. To refresh the
dates before a meeting, run `reset-demo.ps1` and then start again.

## 2. What is in the demo

| Area | Records |
|---|---|
| Sites | Breeder farm, hatchery, broiler farm, feed mill, processing plant and rendering plant at Awash Sebat; 2 BIOS clusters (Awash Fentale, Amibara); Addis liaison office |
| Parent stock | 2 Cobb 500 parent-stock flocks with 28 days of hatching-egg logs |
| Hatchery | 115,000-egg hatchery; 5 closed hatches linked to their parent flock, 1 setting, 1 scheduled |
| Broilers | 5 company flocks of 20,000 birds (3 processed, 2 growing) with daily logs, FCR, Cobb 500 benchmarks and vaccination programme |
| BIOS outgrowers | 10 outgrowers (6 women, 6 youth), 8 contract flocks, chick/feed/vaccine input issues, 4 settlements (1 processed flock left to settle live) |
| Feed mill | 3 formulas (starter, finisher, breeder; with Afar moringa leaf meal) and their BOMs; opening feed stock in 3 warehouses |
| Processing | 8 released Halal lots with yield and Baraka-branded outputs; **1 lot on HACCP hold today** |
| Cold chain | 4 cold rooms, about 640 readings over 30 days, 3 breaches with corrective actions |
| Rendering & waste | Rendering batch per lot (poultry meal, feather meal, oil), litter-to-fertilizer, biogas, wastewater |

## 3. A 15-minute demo script

Follow the chain the way Birnihigo runs it: genetics → hatchery → growing → processing → market, with BIOS and
waste recovery alongside.

1. **Home (Poultry workspace).** One screen covers live birds, today's mortality and feed, birds processed this
   month, cold-chain breaches, women and youth outgrowers, and the trend charts.
2. **Parent stock → hatchery.** *Hatchery → Hatch.* Open a closed hatch: eggs set, actual chicks, hatchability, and
   the **parent flock** it came from. One hatch is in the setter right now.
3. **Company broiler flock.** *Batch* → an active Broiler House flock. FCR, CFCR and the bird count are calculated from
   the daily logs, never typed in. Open a daily log to show cause-coded mortality (heat stress in Afar), feed against
   the Cobb 500 benchmark, and the feed **Stock Entry** it posted in ERPNext.
4. **Feed mill.** *Feed Formula → Broiler Starter 22% CP.* The ingredients include moringa, nutrient targets are
   listed, and a real ERPNext BOM is generated from the formula.
5. **BIOS outgrowers.** *Farmer / Outgrower* list (gender, youth, cohort, cluster) → *BIOS Summary* report (women %,
   youth %, birds placed, net paid).
   - **Live:** settle **Zahra Abdu's** flock. *Settlement → New*, pick her flock, and enter birds delivered and average
     weight from her processing lot. Then use **Actions → Submit for Approval**; the BIOS Manager approves, then
     Finance approves, which submits it and posts the Journal Entry.
   - **Live:** open **Amina Hassen's** settlement (Unpaid) → **Record Payment**. The Payment Entry is pre-filled
     against the settlement's Journal Entry. Submit it, and the settlement shows **Paid**.
   - **Live:** *Input Issue → New* (log in as `bios@`). The form fills the chick item, chick store and rate. Pick
     Mohammed Yassin's flock and enter 200 birds, then **Submit for Approval**. The store keeper (`store@`) approves,
     and the chicks leave stock and are booked to *Outgrower Inputs Recoverable*. The system applies the buy-back bracket, adds the performance bonus (FCR ≤ 1.70
     and mortality ≤ 5%), deducts the chicks, feed and vaccines issued, and shows the net payable. Fatuma Ali's
     earlier settlement shows the opposite case: an FCR of 1.701 just missed the bonus.
6. **Processing & HACCP.** *Processing Batch.* Open today's lot, shown in red as **HACCP Hold** (chiller at 6.2 °C).
   - **Live:** use **Actions → Submit for Approval**. As the QA Manager, **Approve** is blocked by the HACCP gate, so
     **Reject** it. The supervisor clicks **Revise**, changes the chiller temperature to 3.5 (it turns **Pass**),
     and submits again. QA approves, and the lot is released. The meat is received into the cold-room warehouses
     (**View → Stock Entry**, or *Stock Balance* filtered on the Chiller and Frozen Store).
   - Open the newest company lot → **Create → Send By-products to Rendering**. The offal, feathers and blood weights
     are carried over automatically.
7. **Cold chain.** *Cold Chain Compliance* report: compliance % per room. Open a **Breach** reading to show that a
   corrective action is mandatory.
8. **Traceability.** On any released lot, click **Trace Back**. It walks from the lot → products and cold rooms →
   cold-chain readings → rendering → broiler flock (farm or outgrower, vaccinations, feed eaten) → hatch → parent
   flock. *Batch → Traceability* traces forward from a flock to its lots.
9. **Waste recovery.** *Rendering Batch* (recovery %), then *Waste Recovery Log* (litter to organic fertilizer,
   biogas, treated water).
10. **ERPNext underneath.** *Stock Ledger* for the feed items, plus the chart of accounts in ETB. Daily logs and
    stock share one system, so nothing has to be reconciled.

## 4. Configuring approvals and defaults

Open *Poultry → Settings*.

- **Defaults tab:** company, feed, BIOS and chick warehouses, the day-old chick item, the processing-product items,
  and the BIOS accounts. *Setup → Create Default Masters* creates whatever is missing: items, warehouses, accounts,
  the BIOS supplier group and the approver roles.
- **Approvals tab:** list the documents that need approval and who prepares them. Then add the steps in order, each
  with a waiting state and an approver role, and click *Setup → Apply Approval Workflows*.
  - Every document follows the same pattern: Draft → each step → Approved (submitted). Any step can Reject it back,
    and the preparer clicks Revise.
  - To change who approves, edit the role in the table and apply again. Untick **Enabled** to switch approval off
    for a document.
  - Give people the approver roles in *User → Roles*.
- Default matrix:
  - **Processing Lot:** Processing Supervisor prepares → Quality Manager.
  - **Input Issue:** Outgrower Officer prepares → Stock Manager.
  - **Settlement:** Outgrower Officer prepares → BIOS Manager → Accounts Manager.

### Stock and accounts (set up by *Create Default Masters*)

| When | ERPNext entry |
|---|---|
| Processing lot approved | *Material Receipt*: each product goes into its cold room's warehouse, at the standard rate per kg in Settings → Processing Products |
| Input issue approved (with an item) | *Material Issue* from the chick or BIOS store: Dr *Outgrower Inputs Recoverable*, Cr Stock. Services such as vet visits post nothing. Feed in bags is converted to kg. |
| Contract flock daily log | Records feed for FCR only. The feed already left stock through the input issue. |
| Settlement approved | *Journal Entry*: Dr *Outgrower Growing Charges* (charge + bonus), Cr *Outgrower Inputs Recoverable* (deductions), Cr the outgrower as Supplier (net) |
| Record Payment | *Payment Entry* against that Journal Entry. The settlement shows Unpaid, Partly Paid or Paid, and can't be cancelled while payments exist. |
| Cancel | Cancelling a lot, issue or settlement cancels its stock or journal entry |

## 5. What was added for Birnihigo

| Module | New in this version |
|---|---|
| Multi-site | `Poultry Site` master, with a site on sheds, hatcheries, flocks, cold rooms and outgrowers |
| Processing & cold chain | `Poultry Processing Batch` (intake, DOA, condemned, dressing %, outputs, lot number, Halal, HACCP gate that blocks release), `Poultry Cold Room`, `Poultry Cold Chain Log` (auto OK/Breach, corrective action required) |
| Traceability | `parent_flock` on Hatch; **Poultry Traceability** report (lot ↔ parent flock, both directions); Trace buttons on Processing Batch and Batch |
| BIOS outgrowers | BIOS profile on `Poultry Farmer` (program, cohort, gender, auto youth flag, cluster, woreda/kebele, capacity); `Poultry Outgrower Input Issue`; `Poultry Outgrower Settlement` (bracket rate, bonus rule in Poultry Settings, recoverable-input deduction, one settlement per flock); **BIOS Outgrower Summary** report |
| Rendering & waste | `Poultry Rendering Batch` (input/output, recovery %), `Poultry Waste Recovery Log` |
| Reports & dashboard | Processing Yield, Cold Chain Compliance; 6 number cards, 4 trend charts, 4 new workspace sections |
| Fixes | Daily Log feed Stock Entries now post on the log date, not the entry date. The sidebar was converted to Frappe v16's per-module `Sidebar` format; the old `workspace_sidebar/` folder is no longer imported by Frappe 16.6x. |
| Configuration hub | Poultry Settings: defaults, *Create Default Masters*, a configurable approval matrix that generates Frappe Workflows |
| Master data | Connections panels on every master. Live shed occupancy, and shed capacity covers all active flocks. Outgrowers become ERPNext Suppliers automatically. Unique phone per outgrower. House-capacity and inactive-outgrower checks. Cold rooms get a stock warehouse. Growing-charge brackets are checked for gaps and overlaps. |
| Stock & accounts | Lots → meat stock; input issues → stock issue to a recoverable account; settlements → Journal Entry; Record Payment → Payment Entry with payment status. Form helpers: *Standard Output Split*, intake filled from the flock, settlement filled from the processing lot, input defaults by type. Approver roles get the permissions they need automatically. |
| Roles | `Processing Supervisor`, `Outgrower Officer`, `BIOS Manager` (plus ERPNext's `Quality Manager`, `Stock Manager`, `Accounts Manager` as approvers) |
| Tests | `test_birnihigo_extensions.py` (12), `test_master_data_and_approvals.py` (9), `test_stock_and_accounts.py` (7) and `test_e2e_lifecycle.py` (9: create → update → submit → cancel → amend for every document). The original 21 tests still pass, 58 in all. |
| Lifecycle fixes | Daily Log, Chick Transfer and Egg Sale can now be amended (they had no `amended_from`). A cancelled daily log no longer blocks its amendment for the same day, and its Stock Entry link isn't copied. An amended processing lot keeps its lot sequence (`BRK-…-00012-1`). |

## 6. Known limits (fine for a demo, worth knowing)

- Document numbers come from one shared counter across doctypes (Frappe's `format:…{#####}` behaviour), so a first
  record can be numbered `PB-2026-00013`. Names are still unique.
- Meat is valued at a standard rate per kg (Settings), not at the flock's actual cost. Costing a lot from feed, chicks
  and growing charges is a possible next step.
- Meat sales (Sales Orders and Invoices from the cold-room stock) use standard ERPNext Selling; nothing poultry-specific
  is built for them yet.
- The HACCP gate checks the inspections and chiller temperature only. Microbiology and other CCPs would be added once
  Birnihigo's HACCP plan is known.
