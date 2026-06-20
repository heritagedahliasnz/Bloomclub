# THE BLOOM CLUB — MASTER PLATFORM BUILD SPECIFICATION

This is the canonical product spec. All future work flows from this document.
Last updated by founder: 20 Jun 2026.

---

## PROJECT OBJECTIVE

Build a complete Bloom Club ecosystem operating as a single integrated platform:
1. **Public Bloom Club Website**
2. **Bloom Club Console** (HQ Administration)
3. **Grower Portal**
4. **Subscriber Portal**

All four share **one database, one authentication system, one messaging system,
one allocation engine, one territory engine, one payment engine, one reporting engine.**
Every action updates everywhere automatically. No duplicates. One source of truth.

---

## VISUAL DESIGN SYSTEM

- Soft Lilac Backgrounds · Deep Plum Accents · Cream & Kraft Paper Highlights
- Elegant Serif Typography (Cormorant Garamond)
- Heritage Luxury / Premium Stationery aesthetic
- Minimalist Layouts · Responsive Mobile
- All stained-glass PNG icons from the Icon Category Guide used as primary navigation and status language across every portal

Icon Categories: Status & Lifecycle · Payments & Billing · Capacity & Availability · Communications ·
Recognition & Badges · Portal Navigation · Grower Operations · Bloom Club Admin · Subscriber Rewards ·
Community & Events · Utility Interface

---

## PUBLIC WEBSITE PAGES
- Home (Hero · What is Bloom Club · How It Works · Subscription Plans · Meet Growers · Territory Map · Gift Subscriptions · Testimonials · FAQ · Join Now)
- About (Mission · Values · Community · Growers · Seasonal Philosophy)
- Meet Our Growers (auto-populated from approved/active grower profiles)
- Territory Map (rendered NZ outline, NOT Google Maps; active / waitlist / regions / collection points; click region to view growers, join waitlist, subscribe)

---

## SUBSCRIPTION SYSTEM (replaces waitlist)

- **Default season**: 1 January – 31 March (controlled by Season Manager)
- **Sizes**: Small · Medium · Large (editable in Console)
- **Frequency**: Weekly · Fortnightly · Monthly
- **Length**: 4w · 6w · 8w · 10w · Full Season (admin configurable)
- Subscriber chooses start date / length / frequency → system calculates delivery schedule, end date, subscription value

---

## PAYMENT SYSTEM
- **Pay in Full** OR **Payment Plan** (25% non-refundable deposit + balance split automatically, schedule visible)
- Tracks: Deposit Paid · Payment Plan · Paid In Full · Outstanding (using Payment Status icon set)

---

## GIFT SUBSCRIPTIONS
- Customer enters: recipient name, address, email, gift message
- System generates: gift subscription record, gift certificate, postal fulfilment task, email notification
- Status tracked throughout

---

## CONSOLE (operational HQ)
Controls: Applications · Growers · Subscribers · Territories · Allocations · Deliveries · Payments ·
Forecasting · Documents · Messaging · Reports

---

## GROWER APPLICATION STAGES
1. New Applicant · 2. Under Review · 3. More Info Required · 4. Approved ·
5. Awaiting Signature · 6. Onboarding · 7. Active Grower · 8. Declined
Each stage uses matching lifecycle status icons.
On approval: create grower record · activate portal · assign territory · assign documents.

---

## TERRITORY ENGINE
Per grower: Delivery Radius · Collection Points · Territory Boundaries · Capacity Limits.
Prevents allocations outside territory.

---

## ALLOCATION ENGINE
Subscriber joins → engine checks territory + capacity + availability + grower status →
assigns grower → updates Console, Grower Portal, Subscriber Portal automatically.

---

## GROWER PORTAL — Sticker Navigation
Dashboard · My Subscribers · Allocations · Delivery Schedule · Availability · Stem Forecaster ·
Harvest Reports · Payments · Messages · Documents · Grower Network · Farm Profile · Growth Tracker · Settings

---

## SUBSCRIBER PORTAL — Sticker Navigation
Dashboard · My Subscription · My Deliveries · My Grower · Billing & Payments · Gift Subscriptions ·
Flower Preferences · Messages · Bulletin Board · Rewards · My Account

---

## MESSAGING SYSTEM (single platform-wide)
Admin ↔ Grower · Admin ↔ Subscriber · Grower ↔ Subscriber
Attachments · Announcements · Notifications · Message History

---

## DOCUMENT SYSTEM
Information Memorandum · Grower Handbook · Founding Grower Charter · Brand Standards · Delivery Standards ·
Quality Standards · Contractor Agreements.
Track: Viewed · Read · Signed · Expired. Store signature timestamps + accepted version.

---

## DELIVERY ENGINE
Scheduled · Packed · Out For Delivery · Delivered · Collection Ready · Delivery Issue
Photos · Notes · Issue Reporting · History (using matching delivery status icons).

---

## FORECASTING
Growers submit: Stem Forecasts · Harvest Reports · Crop Availability.
Console aggregates: Regional Supply · Seasonal Capacity · Surplus · Shortages.

---

## REPORTING & ANALYTICS
Subscriber Growth · Revenue · Territory Performance · Grower Performance · Delivery Success ·
Capacity Utilisation · Retention. Exportable.

---

## REWARDS & RECOGNITION
**Subscriber**: First Delivery · 12 Week Member · Seasonal · Referral · VIP
**Grower**: Founding · Top · Regional Leader
Auto-awarded badges.

---

## AUTOMATION RULES
- Grower Approved → Create Grower · Activate Portal · Assign Territory · Assign Documents · Send Welcome Email
- Subscriber Joined → Create Subscriber · Activate Portal · Trigger Allocation · Assign Grower · Generate Schedule · Welcome Email
- Grower Updates Delivery → Update Console + Subscriber Portal + History + Notify Subscriber
- Grower Updates Availability → Update Capacity + Allocation Engine + Territory Availability

---

## DATABASE REQUIREMENTS
Single master DB. No duplicates. Every record linked by Subscriber ID · Grower ID · Territory ID · Subscription ID.

---

## FUTURE EXPANSION (architecturally reserved)
Stem Marketplace · Grower Trading · Bloom Club App · Workshop Bookings · Event Management ·
Rewards Marketplace · Community Forums · Regional Distribution Hubs · AI Allocation · Advanced Forecasting

---

## FINAL OBJECTIVE
A robust, scalable Bloom Club ecosystem capable of hundreds of growers, thousands of subscribers,
multiple territories, and future expansion without structural redesign.
