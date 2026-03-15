DAILY_SALES_QUERY = """
query DailySales($query: String!) {
  orders(first: 250, query: $query) {
    edges {
      node {
        id
        totalPriceSet {
          shopMoney {
            amount
            currencyCode
          }
        }
      }
    }
  }
}
"""

ORDER_STATUS_QUERY = """
query OrderStatus($query: String!) {
  orders(first: 1, query: $query) {
    edges {
      node {
        id
        name
        displayFinancialStatus
        displayFulfillmentStatus
        totalPriceSet {
          shopMoney {
            amount
            currencyCode
          }
        }
        createdAt
        updatedAt
      }
    }
  }
}
"""

PRODUCT_SEARCH_QUERY = """
query ProductSearch($query: String!) {
  products(first: 25, query: $query) {
    edges {
      node {
        id
        title
        availableForSale
        variants(first: 1) {
          edges {
            node {
              price
              inventoryQuantity
            }
          }
        }
      }
    }
  }
}
"""

ORDER_ID_BY_NAME_QUERY = """
query OrderIdByName($query: String!) {
  orders(first: 1, query: $query) {
    edges {
      node {
        id
        name
      }
    }
  }
}
"""
