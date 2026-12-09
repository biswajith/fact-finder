import { describe, expect, it } from 'vitest';
import { tilesOf } from './overviewView';

describe('tiles and links', () => {
  it('link the flags and the conflicts to where they are listed, in the chosen view', () => {
    const tiles = tilesOf('durham', 'Bid', 4, { risk: 3, mandatory: 2, unclear: 1 });
    expect(tiles.map((t) => [t.label, t.n])).toEqual([['Open conflicts', 4], ['Risks', 3], ['Mandatory', 2], ['Unclear', 1]]);
    expect(tiles[0].to).toBe('/bids/durham/conflicts');
    expect(tiles[1].to).toBe('/bids/durham/facts?flag=risk&view=Bid');
    expect(tilesOf('durham', 'All', 0, { risk: 0, mandatory: 0, unclear: 0 })[2].to).toBe('/bids/durham/facts?flag=mandatory');
  });
});
