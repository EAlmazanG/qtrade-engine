import type { NextRequest } from 'next/server';
import { forwardLocal } from '../../local-proxy';

function forward(request: NextRequest) {
  return forwardLocal(request, 'capture');
}
export { forward as GET, forward as POST, forward as PUT, forward as DELETE };
