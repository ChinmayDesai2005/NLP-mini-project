import { Link } from "react-router-dom";
import MainLogo from "../../assets/main_logo.svg";
import "./header.css";

function Header() {
  return (
    <div className="header">
      <div className="header-title">NLP Mini Project</div>
      <div>
        Voice based NLP querying and entity extraction
        <div className="header-names">
          Atharva Deore(D17C | 15), Chinmay Desai (D17C | 16)
        </div>
      </div>
    </div>
  );
}

export default Header;
