FROM node:22-alpine
WORKDIR /srv
COPY package.json ./
COPY src ./src
USER node
EXPOSE ${{ values.port }}
CMD ["node", "src/server.js"]
