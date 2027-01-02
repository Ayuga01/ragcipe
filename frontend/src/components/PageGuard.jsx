import { Component } from 'react';

/** Shows a message in place of a page that can't be shown. Another `page` gets a new try. */
export default class PageGuard extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidUpdate(before) {
    if (this.state.failed && before.page !== this.props.page) this.setState({ failed: false });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="page wrap">
        <div className="tray empty" role="alert">
          <h1>This page didn’t open</h1>
          <p>Check your connection, then reload. Your ingredients, recipes and shopping list are kept.</p>
          <button type="button" className="button button--solid" onClick={() => window.location.reload()}>Reload</button>
        </div>
      </div>
    );
  }
}
