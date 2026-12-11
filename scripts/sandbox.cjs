// Preloaded into Juice Shop (node -r). Juice Shop itself stays untouched.
// - every server listens on 127.0.0.1 only (JUICE_BIND overrides it inside Docker,
//   where compose publishes the port on the host's 127.0.0.1)
// - no outbound connection or DNS lookup to anything but loopback. Juice Shop pings
//   alchemy.com at startup, and its SSRF challenge fetches whatever URL a user gives it.
const net = require('node:net');
const dns = require('node:dns');

const BIND = process.env.JUICE_BIND || '127.0.0.1';
// BIND is allowed because listen() looks its own host up; in Docker that host is 0.0.0.0.
const LOCAL = new Set(['localhost', '127.0.0.1', '::1', '::ffff:127.0.0.1', BIND]);
const isLocal = (host) => !host || LOCAL.has(host) || /^127\./.test(host);
const blocked = (what) => console.error(`[sandbox] blocked ${what}`);

const listen = net.Server.prototype.listen;
net.Server.prototype.listen = function (...args) {
  if (typeof args[0] === 'number' || typeof args[0] === 'string') {
    if (typeof args[1] !== 'string') args.splice(1, 0, BIND);
    else args[1] = BIND;
  } else if (args[0] && typeof args[0] === 'object' && 'port' in args[0]) {
    args[0] = { ...args[0], host: BIND };
  }
  return listen.apply(this, args);
};

const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
  const opts = args[0] && typeof args[0] === 'object' ? (Array.isArray(args[0]) ? args[0][0] : args[0]) : { host: args[1] };
  if (!opts.path && !isLocal(opts.host)) {
    blocked(`connect to ${opts.host}:${opts.port}`);
    process.nextTick(() => this.destroy(Object.assign(new Error(`sandbox: ${opts.host} is off limits`), { code: 'ECONNREFUSED' })));
    return this;
  }
  return connect.apply(this, args);
};

const lookup = dns.lookup;
dns.lookup = function (host, ...rest) {
  const cb = rest.at(-1);
  if (!isLocal(host)) {
    blocked(`lookup of ${host}`);
    return process.nextTick(() => cb(Object.assign(new Error(`sandbox: ${host} is off limits`), { code: 'ENOTFOUND' })));
  }
  return lookup.call(this, host, ...rest);
};
dns.promises.lookup = async (host, opts) => {
  if (!isLocal(host)) {
    blocked(`lookup of ${host}`);
    throw Object.assign(new Error(`sandbox: ${host} is off limits`), { code: 'ENOTFOUND' });
  }
  return require('node:dns/promises').lookup.call(null, host, opts);
};
