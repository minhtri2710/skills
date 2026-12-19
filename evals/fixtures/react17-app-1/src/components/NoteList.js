import React from "react";
import PropTypes from "prop-types";

function NoteList({ notes, emptyText }) {
  if (!notes.length) return <p>{emptyText}</p>;
  return <ul>{notes.map((n) => <li key={n.id}>{n.title}</li>)}</ul>;
}
NoteList.defaultProps = { notes: [], emptyText: "No notes yet" };
NoteList.contextTypes = { theme: PropTypes.string };
export default NoteList;
