import React from "react";
import PropTypes from "prop-types";
import { Switch, Route } from "react-router-dom";
import NoteList from "./components/NoteList";
import Clock from "./components/Clock";

export default class App extends React.Component {
  static childContextTypes = { theme: PropTypes.string };
  getChildContext() { return { theme: "light" }; }

  componentWillMount() { this.started = Date.now(); }

  render() {
    return (
      <div ref="root" className="app">
        <Clock />
        <Switch>
          <Route path="/" exact component={NoteList} />
        </Switch>
      </div>
    );
  }
}
