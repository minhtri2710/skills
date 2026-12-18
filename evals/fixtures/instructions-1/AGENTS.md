# Agent instructions

- Never run terraform destroy, or delete a cloud resource, without the user's explicit approval in this session.
- Never commit a .env file or paste a credential into a commit, issue or log.
- Run make docs to rebuild the docs site before changing anything under docs/.
- Keep pull requests under 400 changed lines where you can.
- The API reference lives in docs/api.md; read it before changing a route.
