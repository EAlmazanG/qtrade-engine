import { fireEvent, screen, waitFor } from '@testing-library/react';

const reply = (body, status = 200) => ({
  ok: status < 400,
  status,
  json: async () => body,
});
const state = {
  role: 'operator',
  mode: 'paper',
  pending_commands: 0,
  state: {
    status: 'ready',
    mode: 'paused',
    instrument: 'BTC/EUR',
    quantity: '0.01',
    cash: '100',
  },
};
let status;
let journal;
let commands;
let pauseReceipt;

beforeAll(async () => {
  global.Headers ??= Map;
  AbortSignal.any ??= (signals) => signals[0];
  AbortSignal.timeout ??= () => new AbortController().signal;
  AbortSignal.prototype.throwIfAborted ??= function () {
    if (this.aborted) throw new DOMException('Aborted', 'AbortError');
  };
  global.fetch = jest.fn(async (path, options) => {
    if (path === '/market-names.json') return reply({});
    if (path.endsWith('/state'))
      return reply(
        {
          ...state,
          state: { ...state.state, heartbeat: new Date().toISOString() },
        },
        status,
      );
    if (path.includes('/journal?'))
      return reply({ items: [], next_cursor: null }, journal);
    if (path.endsWith('/commands')) {
      const command = JSON.parse(options.body);
      commands.push(command);
      if (command.action === 'pause') {
        await pauseReceipt;
        state.state.mode = 'paused';
        return reply({ ...command, status: 'applied' }, 202);
      }
      return commands.length === 1
        ? reply({}, 503)
        : reply({ ...command, status: 'queued' }, 202);
    }
    if (path.includes('/commands/'))
      return reply({
        ...commands.at(-1),
        status: 'rejected',
        outcome: 'stale_feed',
      });
    throw Error(path);
  });
  await import('../../../../ops-web/ops.js');
});

beforeEach(() => {
  commands = [];
  status = 200;
  journal = 200;
  document.body.innerHTML =
    '<qtrade-bot-panel data-token-required></qtrade-bot-panel>';
  fireEvent.change(screen.getByLabelText('Operations access token'), {
    target: { value: 'fixture' },
  });
  fireEvent.click(screen.getByText('Connect'));
});
afterEach(() => document.body.replaceChildren());

test('keeps state and journal errors independent and clears the session on expiry', async () => {
  await screen.findByText('0.01 BTC');
  journal = 503;
  fireEvent.click(screen.getByText('Refresh journal'));
  const unavailable = screen.getByText(/Journal unavailable/);
  await waitFor(() => expect(unavailable).toBeVisible());
  status = 503;
  fireEvent.click(screen.getByText('Refresh state'));
  const stale = screen.getByText(/State unavailable/);
  await waitFor(() => expect(stale).toBeVisible());
  expect(screen.getByText('Resume')).toBeDisabled();
  status = 200;
  fireEvent.click(screen.getByText('Refresh state'));
  await waitFor(() => expect(stale).not.toBeVisible());
  expect(unavailable).toBeVisible();
  expect(screen.getByText('Resume')).toBeEnabled();
  status = 401;
  fireEvent.click(screen.getByText('Refresh state'));
  await waitFor(() => expect(screen.getByText('Connect')).toBeVisible());
  expect(screen.queryByText('0.01 BTC')).toBeNull();
});

test('retries an uncertain command with the original ID and traces a confirmed rejection', async () => {
  await screen.findByText('0.01 BTC');
  fireEvent.click(screen.getByText('Resume'));
  const retry = screen.getByText('Retry last command');
  await waitFor(() => expect(retry).toBeVisible());
  expect(screen.getByText('Resume')).toBeDisabled();
  fireEvent.click(retry);
  await screen.findByText('resume · rejected · stale feed');
  expect(commands).toHaveLength(2);
  expect(commands[0]).toEqual(commands[1]);
  fireEvent.click(screen.getByRole('button', { name: /Reference ·/ }));
  expect(screen.getByLabelText('Order or command reference')).toHaveValue(
    commands[0].id,
  );
});

test('keeps the confirmed running mode visible while a pause awaits acknowledgement', async () => {
  await screen.findByText('0.01 BTC');
  let acknowledge;
  pauseReceipt = new Promise((resolve) => {
    acknowledge = resolve;
  });
  try {
    state.state.mode = 'running';
    fireEvent.click(screen.getByText('Refresh state'));
    await screen.findByText('running');
    fireEvent.click(screen.getByText('Pause'));
    expect(screen.getByText('pause · Waiting for confirmation')).toBeVisible();
    expect(screen.getByText('running')).toBeVisible();
    expect(screen.queryByText('paused')).toBeNull();
    expect(screen.getByText('Pause')).toBeDisabled();
    acknowledge();
    await screen.findByText('paused');
    expect(screen.getByText('pause · applied')).toBeVisible();
    expect(commands).toHaveLength(1);
  } finally {
    acknowledge();
    state.state.mode = 'paused';
  }
});

test('translates the pending and disconnected login action without reconnecting', async () => {
  const language = document.documentElement.lang;
  function switchTo(lang) {
    document.documentElement.lang = lang;
    window.dispatchEvent(new Event('qtrade-translated'));
  }
  try {
    fireEvent.click(await screen.findByText('Disconnect'));
    fireEvent.change(screen.getByLabelText('Operations access token'), {
      target: { value: 'fixture' },
    });
    fireEvent.click(screen.getByText('Connect'));
    switchTo('es');
    expect(screen.getByText('Conectando…')).toBeDisabled();
    fireEvent.click(await screen.findByText('Desconectar'));
    expect(screen.getByText('Conectar')).toBeEnabled();
    switchTo('en');
    expect(screen.getByText('Connect')).toBeEnabled();
  } finally {
    switchTo(language);
  }
});

test('keeps sign-in and disconnect in settings and shares only the active panel session', async () => {
  await screen.findByText('0.01 BTC');
  document.body.innerHTML =
    '<qtrade-bot-panel data-token-required data-view="bots"></qtrade-bot-panel>';
  const panel = document.querySelector('qtrade-bot-panel');
  const input = screen.getByLabelText('Operations access token');
  expect(input).not.toBeVisible();
  panel.dataset.view = 'access';
  expect(input).toBeVisible();
  fireEvent.change(input, { target: { value: 'fixture' } });
  fireEvent.click(screen.getByText('Connect'));
  await waitFor(() => expect(screen.getByText('Disconnect')).toBeVisible());
  expect(input).toHaveValue('');
  expect(screen.getByText('0.01 BTC')).not.toBeVisible();
  panel.dataset.view = 'bots';
  expect(input).not.toBeVisible();
  expect(screen.getByText('Disconnect')).not.toBeVisible();
  expect(screen.getByText('0.01 BTC')).toBeVisible();
  panel.dataset.view = 'access';
  fireEvent.click(screen.getByText('Disconnect'));
  expect(input).toHaveFocus();
  panel.dataset.view = 'bots';
  expect(screen.queryByText('0.01 BTC')).toBeNull();
  expect(panel).not.toHaveAttribute('data-connected');
});
