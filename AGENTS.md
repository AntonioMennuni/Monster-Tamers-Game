# Monster Tamers — Instructions for AI agents

## Project specifications

Before making changes, review the [requirements](docs/Monster_Tamer_Functional_RequirementsV2.pdf), [architecture diagram](docs/architecture.png), [system design](docs/system-design.md) and [game rules](<docs/game rules.txt>). Check the [backlog](docs/My_Monster_Tamers_Backlog.xlsx) for the acceptance criteria of the affected stories.

## Architectural constraints

Respect each microservice’s responsibilities and the documented [communication flows](<docs/ms _architecture_and_comm.txt>). Keep each database in a dedicated container. Only its owning service may access it. Use the owner’s API to read or change its data.

## Game rules

Change game rules only at the team’s explicit request. Review the [base monster stats](docs/monsters.txt) before adjusting game balance.

## Security constraints

Preserve OAuth2 authentication, decentralized JWT verification, authorization and ownership checks. Maintain input validation, encryption of sensitive data, TLS and network isolation as described in the [threat model](THREAT_MODEL.md).

## Testing

Update and run the tests relevant to the change using the [test guides](backend/tests/test_guides/). Report the commands and results. Identify any checks you skipped and explain why.

## Code modifications

Limit changes to the requested work. Follow existing conventions, reuse relevant code and avoid unrelated refactoring or reformatting.

## Human supervision

The team makes design decisions. If a request conflicts with the specifications, flag the conflict and cite the relevant documents. Explain the impact and obtain the team’s approval before changing the architecture, service responsibilities or game rules.
