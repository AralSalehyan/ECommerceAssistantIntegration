ORDER_UPDATE_MUTATION = """
mutation OrderUpdate($input: OrderInput!) {
  orderUpdate(input: $input) {
    order {
      id
      name
    }
    userErrors {
      field
      message
      code
    }
  }
}
"""
