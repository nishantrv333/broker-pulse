# Tool selection memo: BI and data stack for a multi-asset broker

**Recommendation:** Power BI Pro on a Microsoft Fabric (or Azure SQL) warehouse in the Azure UAE North region, with the KPI dictionary in this repo as the governed semantic model. It is the cheapest per user at a broker's scale, matches the Excel and Power Query skills most finance and operations teams already have, and keeps client data in the UAE.

Prices are public list prices checked in December 2026; confirm with vendors before buying.

## What the stack has to do

| Need | Why it matters for a broker |
|---|---|
| One source of truth across CRM, trading back office (MT4/MT5/cTrader exports), payment providers, IB/affiliate portal, marketing and support | Department heads currently reconcile numbers by hand |
| Daily refresh with exception alerts | Volatility days change activity, margin and support load within hours |
| Row-level security by department, entity and region | Licensed entities and partners must see only their own data |
| Data residency option in the UAE | Dubai office operates under a UAE CMA licence; keep client data onshore where required |
| Low admin, Excel-friendly | Small data team; most users live in Excel |

## Options compared

| Tool | Pricing model | List price | Cost for 10 builders + 60 viewers | Strength | Watch-out |
|---|---|---|---|---|---|
| **Power BI Pro** | Per user | $14 user/month (PPU $24) | **$980/month ($11,760/year)** | Microsoft 365 and Excel native; Power Query | DAX learning curve |
| Tableau Cloud (Standard) | Per user by role | Creator $75, Explorer $42, Viewer $15 | $1,650/month ($19,800/year) | Best visual exploration; Salesforce fit | Highest per-seat cost for builders |
| Qlik Cloud Analytics | Capacity (data volume) | Starter from $300/month; Premium from $2,750/month for 50 GB | From $2,750/month ($33,000/year) | Unlimited users from Standard up | Cost grows with data volume |
| Looker | Platform + users | Quote only | Quote | LookML semantic layer | Needs a LookML developer; best on BigQuery |

| Warehouse | Pricing | UAE residency | Fit |
|---|---|---|---|
| **Microsoft Fabric / Azure SQL** | Capacity units; F2 about $263/month pay-as-you-go (US West 2 reference rate), reservations save about 41% | UAE North (Dubai) region | One stack with Power BI and Data Factory |
| Snowflake | Usage-based credits and storage | Azure UAE North since 2022; AWS Middle East (UAE) since January 2026 | Cloud-neutral, strong for many sources |
| BigQuery | $6.25 per TiB scanned on demand; first 1 TiB a month free | Confirm a Gulf region meets the rules | Best with Looker and GA4 |

## Scale-up rule for Power BI

Fabric F64 capacity lets people without a Pro licence read reports (check current terms). At about $8,410/month pay-as-you-go (US West 2 reference), F64 only beats Pro licences at around **600 viewers** ($8,410 / $14), or around **350** with a one-year reservation. Stay on Pro until viewer numbers approach that line.

## Roll-out plan

| Weeks | Step | Output |
|---|---|---|
| 1-2 | Agree KPI definitions, owners, targets and thresholds with the Performance Manager | Signed-off `config/kpi_dictionary.csv` |
| 2-4 | Land CRM, back office, payments and support data in the warehouse; port `sql/01-04` | Daily refresh with DQ tests |
| 4-6 | Build the master dashboard and department drill-downs; switch on exception alerts | First monthly pack from the system |
| 6-8 | Train department users (one hour each: reading, filtering, exporting, asking for changes) | Self-service adoption tracked by usage logs |

## Risks

- **Definitions drift** when teams build their own reports: publish one certified semantic model; everything else is a draft.
- **Licence creep**: review inactive Pro licences quarterly.
- **Single-vendor lock-in**: keep SQL in plain files (as in this repo) so the model can move warehouses.

Sources: [Power BI pricing](https://www.microsoft.com/en-us/power-platform/products/power-bi/pricing), [Tableau Cloud pricing](https://www.tableau.com/pricing/cloud), [Qlik pricing](https://www.qlik.com/us/pricing), [Fabric pricing](https://azure.microsoft.com/en-us/pricing/details/microsoft-fabric/), [Fabric pay-as-you-go rates](https://community.fabric.microsoft.com/t5/Fabric-Updates-Blog/Announcing-Microsoft-Fabric-capacities-are-available-for/ba-p/5172353), [Snowflake regions](https://docs.snowflake.com/en/user-guide/intro-regions), [Snowflake on AWS UAE](https://www.snowflake.com/en/news/press-releases/snowflake-launches-aws-deployment-in-uae--building-on-its--2-bil/), [BigQuery pricing](https://cloud.google.com/bigquery/pricing).
