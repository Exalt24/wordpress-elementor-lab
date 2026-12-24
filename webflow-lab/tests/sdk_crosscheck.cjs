// Outside check of the signature: a body signed by webhook_receiver.sign() must pass verifySignature() in Webflow's
// official JavaScript SDK, and a changed body must not. Needs `npm install webflow-api` somewhere:
//   node webflow-lab/tests/sdk_crosscheck.cjs <path to node_modules/webflow-api>
const { execFileSync } = require("child_process");
const path = require("path");

const sdk = require(path.resolve(process.argv[2] || "node_modules/webflow-api"));
const secret = "crosscheck-key";
const timestamp = String(Date.now());
const body = JSON.stringify({ triggerType: "form_submission", payload: { id: "abc", data: { Name: "Zoë Example", Message: "Is 10:00 ok?" } } });

const program = "import sys; sys.path.insert(0, sys.argv[1]); from webhook_receiver import sign; " +
  "print(sign(sys.argv[2], sys.argv[3], sys.stdin.buffer.read()))";
const signature = execFileSync(process.platform === "win32" ? "python" : "python3",
  ["-c", program, path.join(__dirname, ".."), secret, timestamp], { input: Buffer.from(body, "utf8") }).toString().trim();

(async () => {
  const client = new sdk.WebflowClient({ accessToken: "not-used" });
  const headers = { "x-webflow-timestamp": timestamp, "x-webflow-signature": signature };
  const genuine = await client.webhooks.verifySignature({ headers, body, secret });
  const tampered = await client.webhooks.verifySignature({ headers, body: body.replace("10:00", "11:00"), secret });
  console.log(`official SDK: genuine=${genuine} tampered=${tampered}`);
  process.exit(genuine === true && tampered === false ? 0 : 1);
})();
