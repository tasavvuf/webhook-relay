FROM node:24-bookworm-slim
WORKDIR /home/node
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN --mount=type=secret,id=build_ca,target=/run/secrets/build_ca,uid=1000 \
    if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm ci --no-audit --no-fund && npm cache clean --force
COPY --chown=node:node . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--strictPort"]
