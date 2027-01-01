FROM node:24-bookworm-slim
WORKDIR /app
RUN chown node /app
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN --mount=type=secret,id=build_ca,target=/run/secrets/build_ca,uid=1000 \
    if [ -f /run/secrets/build_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/build_ca; fi; \
    npm ci --no-audit --no-fund
COPY --chown=node:node . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--strictPort"]
