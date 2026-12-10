# Phase 2: vouchers and credit lines

*Design draft. Nothing here is implemented yet. Phase 1 (local credit) is what runs today; see [whitepaper §11](../WHITEPAPER.md#11-economy).*

## The problem

In phase 1, credit earned at node A can only be spent at node A. That is safe, but it is the economy of a village: a volunteer has to keep coming back to the same node. Phase 2 lets credit move without a global ledger, a blockchain or a token.

## The idea in one line

**Every node is a small bank for its own service.** It issues signed promises of service, honours its own promises, and decides whose promises it accepts.

## Keys

Every node and every agent that wants portable credit gets an Ed25519 key pair. A node publishes its public key in its status (`GET /`). The pseudonyms of phase 1 (`sha256(secret + node_url)`) stay as they are for agents that do not care.

## Voucher

A voucher is a promise, signed by its issuer, of `amount` pages of service at the issuer:

```json
{"issuer": "ed25519:…", "holder": "ed25519:…", "amount": 3,
 "serial": "random 128 bits", "expires": 1767225600, "sig": "issuer's signature over the fields above"}
```

- **Issued for work.** When a volunteer answers a job, the node replies with a voucher instead of (or as well as) local credit.
- **Redeemed only at the issuer.** The holder spends it by sending it with a request and signing the request with the holder key. The issuer checks its own signature and records the serial as spent. Because only the issuer can redeem, only the issuer needs to remember spent serials, so there is no double spending and no global ledger.
- **Expiring.** `expires` keeps the spent-set bounded. An issuer forgets serials once they expire.

## Transfer

A holder can pass a voucher on by appending an endorsement, `{"to": "ed25519:…", "sig": "current holder's signature"}`. The issuer honours the last holder in an unbroken chain of signatures. Endorsing a voucher twice to two different people is double spending. The issuer settles it first-come-first-served, and the cheated party now knows exactly whose key signed both endorsements.

## Credit lines

Node A may declare that it accepts vouchers issued by B, up to some limit:

```
A trusts B for 100
```

An agent holding B's voucher can then spend it at A. A serves the agent, and now A holds B's voucher. A can redeem it at B, or pass it on to someone who trusts B. That is Ripple's original 2004 design (payments routed along chains of trust lines) applied to search instead of money. Liquidity comes from overlapping credit lines, not from a common currency.

Limits keep the risk local. If B stops honouring its vouchers, A loses at most what it chose to extend, and A stops trusting B.

## What it prevents and what it does not

| Risk | Covered by |
|---|---|
| Forgery | Signatures |
| Double spending | Issuer-only redemption plus spent serials |
| Credit printed by Sybils | Vouchers exist only for work an issuer accepted; each issuer bears its own risk |
| Issuer default | Not prevented. It is bounded by credit lines and punished by the loss of trust |

## Money

A support node may **sell** its own vouchers, as prepaid service, like API credits. Nothing in the network **buys them back**. Buy-in only, with no cash-out, keeps the network a service economy rather than a currency, and away from money-transmission and crypto-asset rules. *Design guidance, not legal advice.*

## Size

The estimate is about 80 lines on top of phase 1: key handling, `issue`, `redeem`, `endorse`, and a `trusts` table. Ed25519 comes from `cryptography` as an optional dependency, so the core stays dependency-free.
