import { useState } from "react";
import "./App.css";
import ElasticSearch from "./pages/ElasticSearch/ElasticSearch";

function App() {
  const [count, setCount] = useState(0);

  return (
    <>
      <ElasticSearch />
    </>
  );
}

export default App;
