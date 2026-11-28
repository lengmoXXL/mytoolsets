package users

import "errors"

type User struct{ ID string }

var (
	users           = map[string]*User{}
	ErrUserNotFound = errors.New("user not found")
)

// GetUserByID returns the user with the given ID.
func GetUserByID(id string) (*User, error) {
	// check whether the user exists
	if _, ok := users[id]; !ok {
		return nil, ErrUserNotFound
	}
	return users[id], nil
}
