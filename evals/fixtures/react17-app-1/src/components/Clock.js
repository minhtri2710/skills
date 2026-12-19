import React from "react";
import ReactDOM from "react-dom";

export default class Clock extends React.Component {
  state = { now: new Date() };
  componentDidMount() {
    this.timer = setInterval(() => this.setState({ now: new Date() }), 1000);
    ReactDOM.findDOMNode(this).classList.add("clock--ready");
  }
  componentWillReceiveProps() { this.setState({ now: new Date() }); }
  componentWillUnmount() { clearInterval(this.timer); }
  render() { return <time>{this.state.now.toLocaleTimeString()}</time>; }
}
