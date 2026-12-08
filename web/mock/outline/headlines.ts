/** MOCK ONLY. Short headlines for each must-show point, keyed `<part key>#<point index>`.
 *  Product implication, not decided by the mock: in the real app these would be written by the outline's plan step
 *  (a new short `headline` field on every must-show point, 3 to 8 words, verb first where natural). */
export const HEADLINES: Record<string, string> = {
  'S1#0': 'Show you understand the City and its work',
  'S1#1': 'Prove the approach meets the RFP requirements',
  'S3#0': 'Give every contact detail asked for',
  'S4#0': 'Prove legal standing to do business in North Carolina',
  'S4#1': 'State legal status and signers clearly',
  'S5#0': 'Show insight into the City’s challenges and scope',
  'S5#1': 'Cover every implementation method element',
  'S5#2': 'Link the solution overview to its components',
  'S5#3': 'Show the solution meets the functional needs',
  'S5#4': 'Show integration with the City’s systems',
  'S6#0': 'List what the City must do or provide',
  'S8#0': 'Explain any possible conflict of interest',
  'S9#0': 'Include the completed diversity form',
  'S10#0': 'Complete the EBOP and UBE forms as instructed',
  'S11#0': 'Back the UBE commitment with real examples',
  'S11#1': 'Submit it separately and answer both questions',
  'S12#0': 'Add only relevant extras, nothing repeated',
  'S13#0': 'Show support quality through the SLA terms',
  'S14#0': 'Prove financial viability with the annual report',
  'S14#1': 'Show financial strength to deliver for the City',
  'S14#2': 'Substantiate strength and viability from the report',
  'S7#0': 'Name partners, roles and who is accountable',
  'S7#1': 'Give the partnership disclosures requested',
  'S15#0': 'Prove Oracle ERP implementation experience',
  'S15#1': 'Show the team and the training plan',
  'S15#2': 'Cover every implementation step',
  'S15#3': 'Show you understand the City’s goals and limits',
  'S15#4': 'Prove the method will succeed in practice',
  'S16#0': 'Show support capability with references',
  'S16#1': 'Describe the ongoing training offered',
  'S16#2': 'Describe maintenance, support and training methods',
  'S16#3': 'Make support and training cost assessable',
  'S17#0': 'Prove Oracle approved partner status',
  'S17#1': 'Prove similar municipal projects in five years',
  'S17#2': 'Show evidence for every selection factor',
  'S17#3': 'Summarize team, method and training plan',
  'S17#4': 'Show capability and financial strength',
  'S17#5': 'Show strength, viability and Oracle experience',
  'S17#6': 'Give indicative costs and module support',
  'S17#7': 'Point to the implementation method answer',
  'S17#8': 'Show the solution meets functional requirements',
  'S17#9': 'Show experience in similar local governments',
  'S17#10': 'Provide case studies and customer references',
  'S17#11': 'Show integration with City systems',
  'S18#0': 'Make the overall price clear',
  'S18#1': 'Break down implementation costs',
  'S18#2': 'Show ongoing support and training costs',
  'S18#3': 'Give clear, complete pricing',
};

/** The headline of a point, or the first words of its text when none is written. */
export function headlineOf(key: string, index: number, text: string): string {
  const h = HEADLINES[`${key}#${index}`];
  if (h) return h;
  const words = text.trim().split(/\s+/);
  const first = words.join(' ').split(/[.;:,]\s/)[0].split(/\s+/);
  const w = first.length <= 8 ? first : first.slice(0, 8);
  return w.join(' ') + (w.length < words.length ? '…' : '');
}
