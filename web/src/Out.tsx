import type { ReactNode } from 'react';
import { Link } from '@astryxdesign/core/Link';

export const Out = ({ href, children }: { href: string; children: ReactNode }) => (
  <Link href={href} target="_blank" rel="noreferrer" hasUnderline color="inherit" type="inherit">
    {children}
  </Link>
);
