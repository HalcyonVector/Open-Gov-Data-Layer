import type { ReactNode } from 'react';
import { Heading } from '@astryxdesign/core/Heading';
import { day } from './data';
import type { Results } from './data';
import { Out } from './Out';

const REPOSITORY = 'https://github.com/HalcyonVector/Open-Gov-Data-Layer';
const Column = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="footer-column">
    <Heading level={2} className="small-title">
      {title}
    </Heading>
    {children}
  </div>
);

const GIVES: Record<string, string> = {
  canada_recalls:
    'vehicles, medical devices, food, drugs and goods, under the Open Government Licence - Canada',
  us_fda_food: 'food enforcement reports',
  france_rappelconso: 'food and goods, under the Licence Ouverte 2.0',
  cpsc_recalls: 'consumer products since 1973',
  eu_safety_gate: 'dangerous non-food products',
  uk_product_safety: 'non-food products, under the Open Government Licence v3.0',
  uk_food_alerts: 'food recalls and allergy alerts, under the same licence',
  india_bis_recalls: 'certified products that failed a standard',
};

export function Footer({ data }: { data: Results }) {
  return (
    <footer className="footer">
      <div className="footer-columns">
        <Column title="About">
          <p>
            A daily record of government recall notices that keeps what each one said before it was
            edited. Photos come from the US CPSC notices they link to.
          </p>
          <p>
            This is a student project, not linked to any government. An edited notice is not
            evidence of wrongdoing.
          </p>
          <p>Changes are seen at most once a day, so an edit undone within a day is missed.</p>
          <p>
            <Out href={REPOSITORY}>Source code</Out>
          </p>
          <p>Page built {day(data.built)}</p>
        </Column>
        <Column title="Data">
          {data.holdings.map((h) => (
            <p key={h.id}>
              <Out href={h.home}>
                {h.agency === 'All product types' ? 'Government of Canada' : h.agency}
              </Out>
              : {GIVES[h.id]}
            </p>
          ))}
          <p>
            <Out href="https://huggingface.co/datasets/Sagnik606/open-gov-data-layer">
              The full dataset
            </Out>
            , with every version
          </p>
        </Column>
        <Column title="References">
          <p>
            <Out href="https://www.w3.org/TR/prov-overview/">W3C PROV</Out>: recording where data
            came from
          </p>
          <p>
            <Out href="https://docs.python.org/3/library/difflib.html">Python difflib</Out>: finding
            the changed words
          </p>
          <p>
            <Out href="https://www.gs1.org/standards/id-keys/gtin">GS1 GTIN</Out>: the barcode
            numbers used to match products
          </p>
          <p>
            <Out href={`${REPOSITORY}#honest-limitations`}>Limitations</Out> of the method
          </p>
        </Column>
      </div>
      <div className="footer-bar">
        <span>
          Built by <b>Sagnik</b>
        </span>
        <span>
          GitHub: <Out href="https://github.com/HalcyonVector">@HalcyonVector</Out>
        </span>
        <Out href={REPOSITORY}>Repository</Out>
        <Out href={`${REPOSITORY}/blob/main/LICENSE`}>MIT License</Out>
      </div>
    </footer>
  );
}
