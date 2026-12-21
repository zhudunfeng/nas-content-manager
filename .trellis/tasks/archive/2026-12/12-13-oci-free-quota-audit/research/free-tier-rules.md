# Research: OCI Always Free compute and volume allowances

- Query: Check the current official Oracle rules for Ampere A1 OCPU/memory hours, AMD micro instances, home-region eligibility, boot/block storage and backups; distinguish account type and service limits from free allowance.
- Scope: external official documentation, mapped to a read-only infrastructure audit.
- Date: 2026-12-13, Asia/Shanghai.

## Findings

### Important current discrepancy: do not assume 4 OCPU / 24 GB for every account

The official **Always Free Resources** page retrieved during this audit now says A1 receives **1,500 OCPU hours and 9,000 GB hours per month**, and describes **2 OCPUs / 12 GB** as the continuous Always Free tenancy equivalent. It also describes one or two A1 instances, 2 OCPU total. This differs from the familiar historical 3,000 / 18,000 (4 / 24) allowance.

The official **Oracle Cloud Price List** simultaneously says **each paid tenancy** receives **3,000 OCPU hours and 18,000 GB hours per month** for A1. That free usage is shared across bare metal, virtual machines and container instances. Therefore VM inventory alone may not cover the entire paid-tenancy A1 usage pool.

The official **Arm-Based Compute** page still says all tenancies, including paid/trial accounts, receive **3,000 / 18,000**. Thus Oracle's public documentation is internally inconsistent. No effective date, migration rule, or grandfathering guarantee for existing 4/24 Always Free instances was found on the retrieved pages. A service limit of 4 OCPUs does not resolve this billing discrepancy, and an already-running 4/24 instance does not prove the entire allocation remains free under the currently advertised rules.

The correct final audit should state account/subscription evidence and preserve this source disagreement. If the account is confirmed PAYG/paid, the explicitly paid-tenancy price-list allowance supports 4/24. For an unupgraded Always Free account, present 2/12 as the current Always Free documentation value and avoid an unsupported claim that 4/24 remains guaranteed free. Actual metering, subscription terms and any account-specific transition notice remain authoritative for charges.

### Monthly hour interpretation

OCPU-hours sum the allocated OCPUs multiplied by their billable running hours; GB-hours separately sum allocated RAM GB multiplied by hours. These are allocation-time allowances, not CPU busy time or actual memory occupancy. The exact month-to-date billing amount must come from metering/usage APIs rather than a single instance snapshot.

As arithmetic examples, a full 31-day month has 744 hours: 2 OCPU / 12 GB continuously uses 1,488 OCPU-hours / 8,928 GB-hours, fitting 1,500 / 9,000. At 4 / 24 the corresponding values are 2,976 / 17,856, fitting 3,000 / 18,000. This small headroom exists because the published limits cover at least 750 hours at those configurations; it does not mean arbitrary extra instances fit for a full month. Increasing CPU while lowering memory does not combine the two allowance pools.

### AMD E2 micro

All tenancies receive up to **two VM.Standard.E2.1.Micro** instances, independently of the A1 OCPU/memory pool. The Always Free page describes each as **1/8 OCPU baseline**, with ability to use additional CPU resources, and **1 GB memory**. Do not describe a micro instance as a dedicated full core merely because a shape metadata field or guest processor count exposes 1 OCPU/vCPU scheduling capacity.

### Region and storage constraints

- Always Free compute must be created in the tenancy **home region**. In regions with multiple availability domains, AMD E2 micro is available in only one AD; A1 can use the supported ADs, with the specific Chuncheon exception stated in the page.
- Boot and block volumes share **200 GB total** of Always Free storage in the home region. It is not 200 GB per instance or a separate 200 GB for boot and data disks.
- The page grants **five total backups**, combining boot-volume and block-volume backups, in the home region. Live volume size and backup count are separate allowance dimensions.
- The same storage and backup allowance is described for eligible paid and free-trial accounts. Non-home-region volumes incur regular charges.
- The compute portion of the same page mentions a 47 GB minimum boot volume, while its storage portion says 50 GB default/minimum. Use actual API volume sizes and do not rely on either conflicting minimum to calculate inventory.
- Deleting an instance does not itself prove its boot volume was deleted. All extant boot/block volumes, including unattached ones, must be counted.

### Limits, quota, eligibility and payment are distinct

The quota/limits service can describe provisionability and available service capacity, but is not itself an invoice or a universal free-tier billing definition. A tenancy can have a paid service limit greater than the free allowance; capacity errors can prevent using an otherwise unused allowance. Home-region eligibility, shape identity, allocated volume GB, backup count, monthly hours and charges all need separate evidence.

## Files found / project patterns

- `.trellis/tasks/archive/2026-12/12-13-oci-free-quota-audit/prd.md:5` — user-authorized scope is a read-only resource/allowance audit; cloud mutation is out of scope.
- `.trellis/tasks/archive/2026-12/12-13-oci-free-quota-audit/prd.md:10` — explicitly distinguishes free allowance, service limits and actual inventory.
- `.trellis/spec/guides/private-connection-records-guide.md:7` — private connection values stay only in ignored local records; research needs no credentials or connection values.
- `.trellis/spec/backend/runtime-contract.md:169` — OCI deployment operations must validate real associations and avoid treating independent layers as interchangeable evidence.

No product implementation or billing contract was changed. No credentials, private connection record or live OCI resource was read by this research subtask.

## External references

All references below are Oracle primary sources, retrieved on the audit date. The local text retrieval independently confirmed the relevant numeric strings in the served HTML.

1. Always Free Resources — current 1,500 / 9,000 A1 statement, AMD micro, region, 200 GB combined storage, five combined backups:
   https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm
2. Oracle Cloud Price List — paid-tenancy 3,000 / 18,000 statement and shared A1 compute pool:
   https://www.oracle.com/cloud/price-list/
3. Arm-Based Compute — remaining all-tenancies 3,000 / 18,000 statement, which conflicts with source 1:
   https://docs.oracle.com/en-us/iaas/Content/Compute/References/arm.htm

## Caveats / Not Found

- Public documentation disagreement prevents a blanket claim that every tenancy has either 2/12 or 4/24 guaranteed free. Account/subscription and actual usage evidence must accompany the conclusion.
- No effective date, existing-instance transition policy, or individual tenancy grandfathering evidence was found.
- This research did not inspect the user's subscription, usage, invoice, instance inventory or service-limit API. Those belong to the main audit.
- The researcher web tool did not return visible reference text consistently, so the main agent should open the URLs in its own web context for valid user-facing citations instead of reusing provisional citation identifiers from messages.
