import app from './App';

describe('App', () => {
  it('builds the application tree', () => {
    expect(app.createRoot()).toBeDefined();
  });
});
