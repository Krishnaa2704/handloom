FROM node:22-slim
WORKDIR /emulator
COPY package.json ./
RUN npm install --no-audit --no-fund && npm cache clean --force
COPY firebase.json .firebaserc start.js ./
EXPOSE 9099
HEALTHCHECK --interval=5s --timeout=3s --retries=30 \
  CMD node -e "fetch('http://127.0.0.1:9099').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "start.js"]
