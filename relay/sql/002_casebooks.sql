-- An imported evaluation set has a separate history from manually reviewed requests.
CREATE TABLE casebooks (
  space text NOT NULL, pack text NOT NULL, version integer NOT NULL,
  rows jsonb NOT NULL CHECK (jsonb_typeof(rows)='array' AND jsonb_array_length(rows)<=250),
  restored_from integer, actor text NOT NULL, note text NOT NULL, at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(space,pack,version),
  FOREIGN KEY(space,pack) REFERENCES heads(space,pack),
  FOREIGN KEY(space,pack,restored_from) REFERENCES casebooks(space,pack,version)
);
