// Protocol §4.1. One advertised method per service. Completion is an
// input supplied by local doubles. No network, credentials or OAuth flow.
const assert = require("node:assert/strict");

module.exports = (validate, root) => {
  const [device, manual] = root.authentication.methods;
  assert.equal(device.flow, "oauth-device");
  assert.equal(manual.flow, "manual");
  const issuer = "https://id.example.org/tenant";
  const clientId = "bdp-public";
  const descriptor = (method) => ({ ...root, authentication: { methods: [method] } });

  const browserLogin = "https://example.org/sign-in";
  const interactive = (methods, url) => ({
    ...root,
    about: `[Sign in](${url})`,
    authentication: { methods, browserLogin: url },
  });
  const valid = validate("ServiceDescriptor");
  for (const methods of [[manual], [device], [device, manual]]) {
    assert.ok(valid(interactive(methods, browserLogin)));
    for (const url of [
      null,
      "/login",
      "http://example.org/",
      "https://user@example.org/",
      browserLogin + "?account=x",
      browserLogin + "#fragment",
    ])
      assert.ok(!valid(interactive(methods, url)));
  }
  assert.ok(!valid(interactive([], browserLogin)));
  assert.ok(!valid({ ...root, authentication: { browserLogin } }));

  // The selected mount and account are local inputs. Only an available
  // method can complete. A denial never changes account or starts fallback.
  function attempt(doc, config, events) {
    const { base, account, methods, registration, issuerMetadata, response } = config;
    if (doc.version !== "0.2.3-rc.8.1.2" || !validate("ServiceDescriptor")(doc)) return false;
    if (!doc.authentication || new URL(base).protocol !== "https:") return false;
    const [method] = doc.authentication.methods;
    const acquire = methods.get(method.flow);
    if (!acquire) return false;
    if (method.flow === "oauth-device") {
      if (
        registration?.service !== base ||
        registration.issuer !== method.issuer ||
        registration.clientId !== method.clientId ||
        issuerMetadata?.issuer !== method.issuer
      )
        return false;
    } else {
      events.push(["guide", method.instructions ?? "administrator"]);
    }
    const grant = acquire(base, account);
    if (grant?.base !== base || grant.account !== account) return false;
    events.push(["read", new URL("-/capabilities", base).href, grant.account]);
    return response === 200;
  }

  const bases = ["https://example.org/", "https://example.org/stores/a/"];
  for (const base of bases) {
    for (const account of ["alice", "bob"]) {
      const events = [];
      const method = (name) => (mount, user) => {
        events.push(["delegate", name, mount, user]);
        return { base: mount, account: user };
      };
      const manualOnly = new Map([["manual", method("manual")]]);
      const deviceOnly = new Map([["oauth-device", method("device")]]);
      const registration = { service: base, issuer, clientId };
      const configured = {
        base,
        account,
        registration,
        issuerMetadata: { issuer },
        methods: new Map([...manualOnly, ...deviceOnly]),
        response: 200,
      };
      const check = (offer, overrides, success, expected) => {
        for (const doc of [descriptor(offer), interactive([offer], browserLogin)]) {
          events.length = 0;
          assert.equal(attempt(doc, { ...configured, ...overrides }, events), success);
          assert.deepEqual(events, expected);
        }
      };
      const read = ["read", base + "-/capabilities", account];
      const provision = ["delegate", "manual", base, account];
      const guide = ["guide", "https://docs.example.org/start"];
      const login = ["delegate", "device", base, account];
      check(manual, {}, true, [guide, provision, read]);
      check({ scheme: "Bearer", flow: "manual" }, { registration: undefined }, true, [
        ["guide", "administrator"],
        provision,
        read,
      ]);
      check(device, {}, true, [login, read]);
      for (const response of [401, 403]) {
        check(manual, { response }, false, [guide, provision, read]);
        check(device, { response }, false, [login, read]);
      }
      check(manual, { methods: deviceOnly }, false, []);
      check(device, { methods: manualOnly }, false, []);
      for (const offer of [manual, device]) check(offer, { methods: new Map() }, false, []);
      for (const untrusted of [
        undefined,
        { ...registration, issuer: "https://other.example.org/" },
        { ...registration, clientId: "other" },
        { ...registration, service: new URL(base).origin },
        { ...registration, service: base + "nested/" },
      ])
        check(device, { registration: untrusted }, false, []);
      for (const issuerMetadata of [undefined, { issuer: "https://other.example.org/" }])
        check(device, { issuerMetadata }, false, []);
      const other = bases.find((mount) => mount !== base);
      check(device, { registration: { ...registration, service: other } }, false, []);
      const insecure = base.replace("https:", "http:");
      check(manual, { base: insecure }, false, []);
      check(
        device,
        { base: insecure, registration: { ...registration, service: insecure } },
        false,
        [],
      );
      check({ ...device, clientId: "advertised-only" }, {}, false, []);
      check(
        { ...device, issuer: "https://other.example.org/" },
        { issuerMetadata: { issuer: "https://other.example.org/" } },
        false,
        [],
      );
      // A local hook cannot turn an unknown advertisement into an offer.
      check(
        { scheme: "Bearer", flow: "unknown" },
        { methods: new Map([["unknown", method("unknown")]]) },
        false,
        [],
      );
      check({ ...device, clientId: "" }, {}, false, []);
      check({ ...manual, instructions: "invalid" }, {}, false, []);
      check({ ...manual, helper: "remote" }, {}, false, []);
      for (const doc of [
        { ...descriptor(manual), version: "0.2.3-rc.7.1" },
        { ...descriptor(manual), version: "0.2.3-rc.8" },
        { version: root.version },
      ]) {
        events.length = 0;
        assert.equal(attempt(doc, configured, events), false);
        assert.deepEqual(events, []);
      }
      for (const result of [
        undefined,
        { base },
        { account },
        { base: other, account },
        { base, account: "other" },
        { base, account: account === "alice" ? "bob" : "alice" },
      ]) {
        const incomplete = (name) => (mount, user) => {
          events.push(["delegate", name, mount, user]);
          return result;
        };
        const methods = new Map([
          ["manual", incomplete("manual")],
          ["oauth-device", incomplete("device")],
        ]);
        check(device, { methods }, false, [login]);
        check(manual, { methods }, false, [guide, provision]);
      }
    }
  }
};
