import { renderToString } from 'react-dom/server';
import { Page } from './Page';
import type { Results } from './data';

export const render = (data: Results) => renderToString(<Page data={data} />);
