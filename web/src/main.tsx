import { createRoot, hydrateRoot } from 'react-dom/client';
import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import './themes/notice/notice.css';
import '@fontsource-variable/gabarito';
import '@fontsource/bagel-fat-one/latin-400.css';
import '@fontsource/courier-prime/latin-400.css';
import '@fontsource/courier-prime/latin-700.css';
import './styles.css';
import { Page } from './Page';

const root = document.getElementById('root')!;
const page = <Page data={JSON.parse(document.getElementById('results')!.textContent!)} />;
if (root.hasChildNodes()) hydrateRoot(root, page);
else createRoot(root).render(page);
