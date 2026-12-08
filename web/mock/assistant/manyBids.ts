/** Forty-six more bids, a fixed list (no randomness) so the Bids page can be designed for 50. Made-up names, none from a real RFP.
 *  Dates are spread around the mock "today", 8 Dec 2026; `ch` is how many days ago the bid last changed. */
export type BidStatus = 'Reading' | 'Read' | 'Submitted' | 'Won' | 'Lost' | 'No-bid';

export interface GeneratedBid {
  id: string; name: string; customer: string; due: string | null; status: BidStatus; owner: string; shared: boolean;
  docs: number; facts: number; conflicts: number; ai: string; ch: number;
}

const ME = 'You';
const PRIYA = 'Priya Nair';
const MARCUS = 'Marcus Webb';
const ELENA = 'Elena Rossi';
const TOM = 'Tom Okafor';

type Row = [name: string, customer: string, due: string | null, status: BidStatus, owner: string, docs: number, facts: number, conflicts: number, ai: string, ch: number];
const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

const rows: Row[] = [
  // Still open, in due-date order (the first is overdue)
  ['Harbourview Port Cargo Terminal', 'Harbourview Port Authority', '2026-12-05', 'Read', PRIYA, 6, 402, 2, 'Late addendum read · due date not confirmed', 0],
  ['Meridian Water Main Renewal', 'Meridian Water Company', '2026-12-11', 'Read', ME, 5, 268, 1, '1 conflict on the bond amount · pricing form read', 1],
  ['Lakeside University Campus Wi-Fi', 'Lakeside University', '2026-12-16', 'Read', ELENA, 4, 187, 0, 'All gates read · no open conflicts', 3],
  ['Eastfield Hospital Porter Services', 'Eastfield NHS Foundation Trust', '2026-12-17', 'Read', TOM, 5, 233, 3, '3 conflicts between the tender and clarification 2', 2],
  ['Brightwater Waste Collection', 'Brightwater Borough Council', '2026-12-22', 'Read', ME, 8, 511, 4, 'Staff transfer schedule read · 4 conflicts on service levels', 4],
  ['Stonebridge Rail Signalling', 'Stonebridge Rail Ltd', '2026-12-23', 'Read', MARCUS, 9, 604, 2, 'Safety case requirements found · 2 gates open', 6],
  ['Oakmoor Leisure Centre Refurb', 'Oakmoor Parish Council', '2026-12-29', 'Read', ME, 3, 142, 0, 'Small bid · ready for go/no-go', 9],
  ['Kestrel Airport Baggage Systems', 'Kestrel Airport Group', '2027-01-05', 'Read', PRIYA, 7, 390, 1, '1 conflict on the liquidated damages cap', 5],
  ['Hollis Retail Parks Security', 'Hollis Property Group', '2027-01-08', 'Read', MARCUS, 3, 119, 0, 'Insurance levels found · no open conflicts', 12],
  ['Ashford Highways Maintenance', 'Ashford City Council', '2027-01-14', 'Read', ELENA, 6, 428, 0, 'Scoring weights read · price is 40%', 7],
  ['Fairhaven Schools Catering', 'Fairhaven County Council', '2027-01-19', 'Read', MARCUS, 4, 176, 1, 'Allergen rules differ between two documents', 15],
  ['Redwood Claims Portal', 'Redwood Mutual', '2027-01-28', 'Read', ME, 5, 249, 2, '2 must-knows not found · security questionnaire read', 8],
  ['Quayside Marina Dredging', 'Quayside Harbour Board', '2027-02-04', 'Read', ELENA, 4, 163, 0, 'Environmental permit requirement found', 20],
  ['Cobalt Data Centre Fit-out', 'Cobalt Digital Ltd', '2027-02-09', 'Read', TOM, 6, 331, 0, 'Programme dates read · no open conflicts', 11],
  ['Pennine Bus Franchise', 'Pennine Transport Authority', '2027-02-18', 'Reading', ME, 8, 0, 0, 'Reading document 5 of 8 · a few minutes left', 0],
  ['Westgate Pathology Lab', 'Westgate Hospitals Trust', '2027-03-02', 'Read', PRIYA, 5, 287, 1, 'Addendum 1 moved the questions date', 10],
  ['Greenfield Solar Farm EPC', 'Greenfield Energy', '2027-03-10', 'Read', ME, 4, 198, 0, 'Grid connection dates read', 14],
  ['Newfield Academies ICT Service', 'Newfield Academy Trust', '2027-03-17', 'Read', ME, 5, 211, 1, 'Service credits unclear · 1 conflict', 16],
  ['Delmar Housing Repairs Framework', 'Delmar Housing Association', '2027-03-25', 'Read', ELENA, 7, 356, 5, '5 conflicts, most on the response times', 6],
  ['Summit Fibre Rollout', 'Summit Telecom', '2027-04-08', 'Reading', MARCUS, 6, 0, 0, 'Reading document 2 of 6 · about ten minutes left', 0],
  ['Corvus Core Systems Migration', 'Corvus Bank plc', '2027-04-30', 'Read', TOM, 10, 702, 3, '3 conflicts on the data residency terms', 9],
  ['Ironbridge Visitor Centre', 'Ironbridge Heritage Trust', '2027-05-14', 'Read', ME, 3, 121, 0, 'Grant funding conditions found', 24],
  ['Sandpiper Coastal Defence', 'Sandpiper District Council', '2027-05-27', 'Read', TOM, 6, 274, 1, 'Tidal working windows read', 18],
  ['Larkfield Police Fleet', 'Larkfield Police Authority', '2027-06-03', 'Read', PRIYA, 6, 301, 1, 'Vehicle spec read · 1 conflict on delivery dates', 13],
  ['Tidewater Ferry Terminals', 'Tidewater Council', '2027-06-25', 'Reading', ELENA, 5, 0, 0, 'Reading document 1 of 5', 0],
  ['Alder Framework Pre-qualification', 'Alder Procurement Hub', null, 'Read', ME, 2, 76, 0, 'No due date found · ask the buyer', 21],
  ['Marlow Estates Cleaning', 'Marlow Estates Ltd', null, 'Read', TOM, 3, 98, 0, 'Waiting for the invitation to tender', 30],
  // Closed
  ['Northvale Sewer Rehabilitation', 'Northvale Water', '2026-12-03', 'Submitted', ME, 7, 455, 0, 'Submitted 3 Dec · no clarification open', 5],
  ['Crestline Airport Parking', 'Crestline Airport Ltd', '2026-12-18', 'Submitted', MARCUS, 4, 190, 0, 'Submitted early · awaiting the buyer', 3],
  ['Elmstead Care Homes Catering', 'Elmstead Care Group', '2026-11-27', 'Submitted', PRIYA, 5, 234, 0, 'Submitted 27 Nov · award expected in January', 11],
  ['Bayview Digital Services', 'Bayview Council', '2026-11-19', 'Submitted', TOM, 6, 312, 0, 'Submitted 19 Nov · clarification answered', 19],
  ['Highmoor Prison Maintenance', 'Highmoor Justice Services', '2026-11-12', 'Submitted', ELENA, 8, 480, 0, 'Submitted 12 Nov · award expected in February', 26],
  ['Portico Arts Centre Ticketing', 'Portico Arts Trust', '2027-01-12', 'Submitted', ELENA, 3, 131, 0, 'Submitted early · awaiting the buyer', 8],
  ['Silverline Metro Rolling Stock', 'Silverline Transit', '2026-11-05', 'Submitted', PRIYA, 11, 740, 0, 'Submitted 5 Nov · best and final offer requested', 29],
  ['Tamar Valley Cycle Network', 'Tamar Valley Council', '2026-10-30', 'Submitted', TOM, 4, 205, 0, 'Submitted 30 Oct · no news yet', 35],
  ['Kingsmead Primary Care Estates', 'Kingsmead Health Partnership', '2026-10-14', 'Won', ME, 6, 338, 0, 'Won · contract start 4 Jan', 27],
  ['Orchard Park Facilities', 'Orchard Park Estates', '2026-09-22', 'Won', MARCUS, 5, 276, 0, 'Won · mobilisation under way', 40],
  ['Blackwell Water Telemetry', 'Blackwell Water', '2026-08-30', 'Won', ELENA, 4, 221, 0, 'Won · contract signed', 60],
  ['Marston Heat Network', 'Marston Energy Services', '2026-10-02', 'Won', TOM, 7, 399, 0, 'Won · kick-off held', 33],
  ['Dunmore Library IT', 'Dunmore County Council', '2026-09-15', 'Lost', PRIYA, 4, 187, 0, 'Lost · price scored 12 points behind', 45],
  ['Foxglove Student Housing', 'Foxglove Universities Group', '2026-10-21', 'Lost', PRIYA, 5, 244, 0, 'Lost · debrief received', 38],
  ['Thornbury Rail Depot Cleaning', 'Thornbury Rail Services', '2026-11-06', 'Lost', MARCUS, 3, 140, 0, 'Lost · the incumbent kept it', 28],
  ['Ravenscar Offshore Cabling', 'Ravenscar Wind Ltd', '2026-11-20', 'No-bid', TOM, 4, 54, 0, 'No-bid · the vessel requirement is out of reach', 17],
  ['Wexford Street Lighting', 'Wexford Borough Council', '2026-10-08', 'No-bid', ELENA, 3, 61, 0, 'No-bid · contract too small', 36],
  ['Ambrose Training Estate', 'Ambrose Estates Agency', '2026-11-14', 'No-bid', PRIYA, 5, 88, 0, 'No-bid · security clearance not held', 23],
  ['Pemberley Hotels Linen', 'Pemberley Hotels', '2026-09-29', 'No-bid', MARCUS, 2, 47, 0, 'No-bid · outside our service area', 42],
];

const SHARED = new Set(['harbourview-port-cargo-terminal', 'lakeside-university-campus-wi-fi', 'stonebridge-rail-signalling', 'kestrel-airport-baggage-systems', 'hollis-retail-parks-security', 'fairhaven-schools-catering', 'cobalt-data-centre-fit-out', 'westgate-pathology-lab', 'summit-fibre-rollout', 'corvus-core-systems-migration', 'sandpiper-coastal-defence', 'tidewater-ferry-terminals', 'crestline-airport-parking', 'elmstead-care-homes-catering', 'highmoor-prison-maintenance', 'silverline-metro-rolling-stock', 'orchard-park-facilities', 'marston-heat-network']);

export const GENERATED: GeneratedBid[] = rows.map(([name, customer, due, status, owner, docs, facts, conflicts, ai, ch]) => ({
  id: slug(name), name, customer, due, status, owner, shared: owner !== ME && SHARED.has(slug(name)), docs, facts, conflicts, ai, ch,
}));
