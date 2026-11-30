import type { NextRequest } from 'next/server';
import { forwardLocal } from '../../../local-proxy';

function forward(request: NextRequest) {
  return forwardLocal(request, 'operations');
}
export { forward as GET, forward as POST };
