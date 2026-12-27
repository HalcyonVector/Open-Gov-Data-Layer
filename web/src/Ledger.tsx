import { useState } from 'react';
import { Button } from '@astryxdesign/core/Button';
import { Heading } from '@astryxdesign/core/Heading';
import { Text } from '@astryxdesign/core/Text';
import { day, median } from './data';
import type { Results } from './data';
import { Out } from './Out';

const SHOWN = 10;

export function Ledger({ pairs }: { pairs: Results['pairs'] }) {
  const [isAll, setAll] = useState(false);
  const france = pairs.filter((p) => p.days < 0).length;
  const uk = pairs.filter((p) => p.days > 0).length;
  const sorted = [...pairs].sort((a, b) => Math.abs(b.days) - Math.abs(a.days));
  return (
    <section className="ledger" aria-labelledby="ledger-title">
      <div className="ledger-text">
        <Heading level={2} id="ledger-title" className="small-title">
          The same product, recalled in France and the UK
        </Heading>
        <Text as="p" display="block">
          {pairs.length} products carry the same barcode in both countries’ notices. France
          published first for {france} of them and the UK for {uk}. The median gap was{' '}
          {median(pairs.map((p) => Math.abs(p.days)))} days.
        </Text>
        <Text as="p" display="block" className="quiet">
          Most UK notices give no usable barcode, so many shared products are missing. A later
          notice can also mean the product reached that country later.
        </Text>
      </div>
      <div className="receipt">
        <table>
          <thead>
            <tr>
              <th scope="col">Product</th>
              <th scope="col">France</th>
              <th scope="col">United Kingdom</th>
              <th scope="col">Days apart</th>
            </tr>
          </thead>
          <tbody>
            {(isAll ? sorted : sorted.slice(0, SHOWN)).map((p) => (
              <tr key={p.url}>
                <th scope="row">{p.title}</th>
                <td data-label="France" data-first={p.days < 0 || undefined}>
                  <Out href={p.fr_url}>{day(p.fr)}</Out>
                </td>
                <td data-label="UK" data-first={p.days > 0 || undefined}>
                  <Out href={p.url}>{day(p.uk)}</Out>
                </td>
                <td data-label="Days apart">{Math.abs(p.days)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!isAll && pairs.length > SHOWN && (
          <Button
            label={`Show all ${pairs.length} products`}
            size="lg"
            onClick={() => setAll(true)}
          />
        )}
      </div>
    </section>
  );
}
