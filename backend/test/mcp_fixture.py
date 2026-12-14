from mcp.server.fastmcp import FastMCP

RESULT = "available: 42"
service = FastMCP("Inventory")


@service.tool()
def lookup() -> str:
    """Return the sample inventory count."""
    return RESULT


if __name__ == "__main__":
    service.run(transport="stdio")
