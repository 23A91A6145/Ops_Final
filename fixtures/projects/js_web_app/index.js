export function retry(attempt) {
  return attempt < 3 ? attempt + 1 : 3;
}

export class Client {
  constructor() {
    this.attempts = 0;
  }

  connect() {
    this.attempts = retry(this.attempts);
    return this.attempts;
  }
}
